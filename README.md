# dishbon-social

Code that posts Dishbon's content to Instagram, Facebook, YouTube and Pinterest. Started 09/12/2026, posting from January 2027.

This repo is **public on purpose** (GitHub Actions minutes are free for public repos). It holds code only.
The queue, captions, posting log and media live in the private repo `dishbon-social-content`; keys live in this repo's
Actions secrets, which are never shown. Run logs here say only which item went to which platform.

## How it works
- `post.py` reads `queue.json` from the content repo (CONTENT_DIR), posts every due item that Tal approved (`"approved": true`),
  and records each platform in `posted.json` there, so nothing posts twice and a failed platform is retried.
- Before posting it checks each platform is on Dishbon's own account.
- `--dry-run` checks keys, accounts and items; `--test <id>` posts to private places only
  (YouTube unlisted, Facebook unpublished, Instagram processed but not published, a secret Pinterest board).
- `.github/workflows/post.yml`: checks out the content repo, runs `post.py`, saves the log back. Triggered from the Mac
  (`mac/dispatch.sh`, launchd, only when an item is due), with a daily backup run.
- `.github/workflows/pinterest-keepalive.yml`: Pinterest keys last 30 days; renewed weekly and stored back in the secret.
- `auth/`: one-time sign-ins (YouTube, Pinterest). `tools/`: set secrets, upload media to the content repo, set profiles.
