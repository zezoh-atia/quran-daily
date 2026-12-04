#!/usr/bin/env python3
"""
Upload a video to TikTok as a private post (privacy_level = SELF_ONLY).

Flow: refresh access token -> query creator info -> init direct post ->
upload the file in chunks -> poll until the post is complete.

The refresh token rotates on every use, so the new one is written to an
encrypted state file right after the refresh (before anything else can fail).
The state file is encrypted with TIKTOK_CLIENT_SECRET via openssl.
"""
import json
import os
import subprocess
import sys
import time

import requests

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
CREATOR_URL = "https://open.tiktokapis.com/v2/post/publish/creator_info/query/"
INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"

STATE_PATH = os.environ.get("TIKTOK_STATE_PATH", "state/tiktok.enc")
CHUNK_SIZE = 10 * 1024 * 1024          # TikTok: 5 MB min, 64 MB max per chunk
SINGLE_UPLOAD_LIMIT = 64 * 1024 * 1024  # one chunk is allowed up to 64 MB
MAX_CHUNKS = 1000


def encrypt_to_file(text: str, key: str, path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    env = dict(os.environ, TT_STATE_KEY=key)
    subprocess.run(
        ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-salt",
         "-pass", "env:TT_STATE_KEY", "-out", path],
        input=text.encode(), check=True, env=env,
    )


def decrypt_file(path: str, key: str) -> dict:
    env = dict(os.environ, TT_STATE_KEY=key)
    res = subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "100000", "-salt",
         "-pass", "env:TT_STATE_KEY", "-in", path],
        check=True, capture_output=True, env=env,
    )
    return json.loads(res.stdout.decode())


def load_state(client_secret: str) -> dict:
    if os.path.exists(STATE_PATH):
        try:
            return decrypt_file(STATE_PATH, client_secret)
        except Exception as exc:  # noqa: BLE001
            print(f"warning: could not read state file ({exc}); falling back to the secret", file=sys.stderr)
    return {}


def refresh_access_token(client_key: str, client_secret: str, refresh_token: str) -> dict:
    res = requests.post(
        TOKEN_URL,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=60,
    )
    payload = res.json() if res.content else {}
    if not payload.get("access_token"):
        raise SystemExit(f"token refresh failed: HTTP {res.status_code} {payload}")
    return payload


def query_creator(access_token: str) -> dict:
    res = requests.post(
        CREATOR_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json={},
        timeout=60,
    )
    payload = res.json()
    data = payload.get("data") or {}
    if not data:
        raise SystemExit(f"creator_info failed: {payload}")
    return data


def init_post(access_token: str, caption: str, video_size: int, privacy: str) -> dict:
    if video_size <= SINGLE_UPLOAD_LIMIT:
        chunk_size = video_size
        chunk_count = 1
    else:
        chunk_size = CHUNK_SIZE
        chunk_count = video_size // chunk_size  # the last chunk absorbs the remainder
    if chunk_count > MAX_CHUNKS:
        raise SystemExit(f"video too large: {chunk_count} chunks")

    body = {
        "post_info": {
            "title": caption[:2200],
            "privacy_level": privacy,
            "disable_comment": False,
            "disable_duet": True,
            "disable_stitch": True,
            "video_cover_timestamp_ms": 1000,
        },
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": video_size,
            "chunk_size": chunk_size,
            "total_chunk_count": chunk_count,
        },
    }
    res = requests.post(
        INIT_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json=body,
        timeout=120,
    )
    payload = res.json()
    data = payload.get("data") or {}
    if not data.get("upload_url"):
        raise SystemExit(f"init failed: HTTP {res.status_code} {payload}")
    data["_chunk_size"] = chunk_size
    data["_chunk_count"] = chunk_count
    return data


def init_inbox(access_token: str, video_size: int) -> dict:
    """Draft upload: the video lands in the creator's TikTok inbox to post by hand.

    The inbox path takes no post_info, so there is no privacy level to set and
    the unaudited-app private-account rule does not apply to it.
    """
    if video_size <= SINGLE_UPLOAD_LIMIT:
        chunk_size = video_size
        chunk_count = 1
    else:
        chunk_size = CHUNK_SIZE
        chunk_count = video_size // chunk_size
    if chunk_count > MAX_CHUNKS:
        raise SystemExit(f"video too large: {chunk_count} chunks")

    body = {
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": video_size,
            "chunk_size": chunk_size,
            "total_chunk_count": chunk_count,
        },
    }
    res = requests.post(
        INBOX_INIT_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json=body,
        timeout=120,
    )
    payload = res.json()
    data = payload.get("data") or {}
    if not data.get("upload_url"):
        raise SystemExit(f"inbox init failed: HTTP {res.status_code} {payload}")
    data["_chunk_size"] = chunk_size
    data["_chunk_count"] = chunk_count
    return data


def upload_chunks(upload_url: str, path: str, chunk_size: int, chunk_count: int) -> None:
    total = os.path.getsize(path)
    with open(path, "rb") as fh:
        for index in range(chunk_count):
            start = index * chunk_size
            end = total - 1 if index == chunk_count - 1 else start + chunk_size - 1
            fh.seek(start)
            blob = fh.read(end - start + 1)
            headers = {
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes {start}-{end}/{total}",
            }
            for attempt in range(1, 4):
                res = requests.put(upload_url, headers=headers, data=blob, timeout=600)
                if res.status_code in (201, 206):
                    print(f"chunk {index + 1}/{chunk_count}: {res.status_code}")
                    break
                if res.status_code >= 500 and attempt < 3:
                    print(f"chunk {index + 1}: HTTP {res.status_code}, retrying")
                    time.sleep(5 * attempt)
                    continue
                raise SystemExit(
                    f"chunk {index + 1}/{chunk_count} failed: HTTP {res.status_code} {res.text[:300]}"
                )


def wait_for_publish(access_token: str, publish_id: str, timeout_sec: int = 900) -> dict:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        res = requests.post(
            STATUS_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={"publish_id": publish_id},
            timeout=60,
        )
        data = (res.json() or {}).get("data") or {}
        status = data.get("status", "unknown")
        print(f"status: {status} (uploaded {data.get('uploaded_bytes', 0)} bytes)")
        if status in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"):
            return data
        if status == "FAILED":
            raise SystemExit(f"publish failed: {data.get('fail_reason')}")
        time.sleep(20)
    raise SystemExit("timed out waiting for the post to finish processing")


def main() -> None:
    client_key = os.environ["TIKTOK_CLIENT_KEY"]
    client_secret = os.environ["TIKTOK_CLIENT_SECRET"]
    video_path = os.environ["VIDEO_PATH"]
    caption = os.environ.get("CAPTION", "Quran")
    privacy = os.environ.get("PRIVACY_LEVEL", "SELF_ONLY")
    mode = os.environ.get("UPLOAD_MODE", "draft").lower()

    state = load_state(client_secret)
    refresh_token = state.get("refresh_token") or os.environ.get("TIKTOK_REFRESH_TOKEN")
    if not refresh_token:
        raise SystemExit("no refresh token: set TIKTOK_REFRESH_TOKEN or provide state/tiktok.enc")

    tokens = refresh_access_token(client_key, client_secret, refresh_token)
    state = {
        "refresh_token": tokens.get("refresh_token", refresh_token),
        "open_id": tokens.get("open_id", state.get("open_id")),
        "scope": tokens.get("scope"),
        "refresh_expires_in": tokens.get("refresh_expires_in"),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    encrypt_to_file(json.dumps(state), client_secret, STATE_PATH)
    print("refresh token rotated and saved to", STATE_PATH)

    access_token = tokens["access_token"]

    size = os.path.getsize(video_path)
    if mode == "draft":
        print("upload mode: draft (inbox)")
        post = init_inbox(access_token, size)
    else:
        creator = query_creator(access_token)
        options = creator.get("privacy_level_options") or []
        print("creator:", creator.get("creator_username"), "| privacy options:", options)
        if privacy not in options:
            raise SystemExit(
                f"privacy level {privacy} not offered for this account: {options}. "
                "An unaudited app can only post to a private account."
            )
        post = init_post(access_token, caption, size, privacy)
    print("publish_id:", post.get("publish_id"))
    upload_chunks(post["upload_url"], video_path, post["_chunk_size"], post["_chunk_count"])
    result = wait_for_publish(access_token, post["publish_id"])
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
