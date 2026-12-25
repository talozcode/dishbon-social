#!/bin/bash
# Mac clock for the GitHub post job (09/12/2026). launchd (com.dishbon.social-dispatch) runs this at :05 and :35.
# GitHub Actions on a private repo costs money per minute, so it triggers GitHub ONLY when an approved queue item is due
# and not yet posted on every platform (checked against the repo's posted.json). Nothing posts from the Mac itself.
cd "$HOME/Projects/dishbon-social-content" || exit 1   # queue.json lives in the private content repo
. "$HOME/.config/claude-vault/reference_talozcode_github_pat.env"; T=$(echo "$GITHUB_PAT_TALOZCODE" | tr -d "'")
posted=$(curl -s -H "Authorization: Bearer $T" -H "Accept: application/vnd.github.raw" "https://api.github.com/repos/talozcode/dishbon-social-content/contents/posted.json")
due=$(POSTED="$posted" python3 -c "
import json, os
from datetime import datetime, timezone
try: posted = json.loads(os.environ['POSTED']); assert isinstance(posted, dict)
except Exception: posted = {}
now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')
if now < '2027-01-15 08:00': print(0); raise SystemExit   # posting starts on launch day (Tal 25/12/2026); same floor as post.py
q = json.load(open('queue.json'))['posts']
print(sum(1 for x in q if x.get('approved') is True and x.get('at', '9999') <= now and any(p not in posted.get(x['id'], {}) for p in x.get('platforms', []))))")
mkdir -p logs   # (in the content folder)
if [ "${due:-0}" -gt 0 ]; then
  code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $T" -H "Accept: application/vnd.github+json" \
    "https://api.github.com/repos/talozcode/dishbon-social/actions/workflows/post.yml/dispatches" -d '{"ref":"main"}')
  echo "$(date '+%F %T') due=$due post.yml $code" >> logs/dispatch.log
fi
