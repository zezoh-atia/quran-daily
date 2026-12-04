# quran-daily

Personal automation: renders a short Quran recitation video once a day and
uploads it to its owner's own TikTok account as a **private** post
(`privacy_level = SELF_ONLY`) through the TikTok Content Posting API.

- `scripts/build_video.py` — fetches the recitation audio and the Uthmani text
  from AlQuran Cloud (Mishary Alafasy), times one subtitle per ayah, and renders
  a 1080x1920 MP4 with ffmpeg and libass.
- `scripts/tiktok_upload.py` — refreshes the TikTok access token, asks for
  creator info, creates the post, uploads the file in chunks and waits until
  processing finishes.
- `docs/` — GitHub Pages content: the app's public pages and the OAuth callback
  that shows the authorization code to copy back.
- `state/tiktok.enc` — the rotating refresh token, encrypted with the app's
  client secret (AES-256 via openssl). It is the only file the workflow commits
  back to the repo.
- `.github/workflows/daily.yml` — the schedule and the steps that run it.

## Schedule

Every day at 18:00 UTC (20:00 in Cairo; 21:00 while Egypt is on summer time),
or on demand from the Actions tab (`Run workflow`, optional surah number).

## Secrets

Set these under Settings → Secrets and variables → Actions:

| Secret | What it is |
| --- | --- |
| `TIKTOK_CLIENT_KEY` | App client key (developer portal → Credentials) |
| `TIKTOK_CLIENT_SECRET` | App client secret; also the state-file encryption key |
| `TIKTOK_REFRESH_TOKEN` | Bootstrap refresh token; after the first run the rotated token lives in `state/tiktok.enc` |

## Notes

- TikTok caps API uploads at 10 minutes, so only surahs whose audio fits in
  about 9.5 minutes are used.
- An unaudited app can only post `SELF_ONLY`, and the TikTok account itself must
  be set to private at posting time.
- The TikTok refresh token rotates on every use. The workflow commits the new
  encrypted token back after each run; do not delete `state/tiktok.enc`.
