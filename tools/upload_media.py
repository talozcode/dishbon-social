"""Upload media for queue.json items to the release 'content' of the PRIVATE repo dishbon-social-content (the GitHub runs download from there).
Usage: python3 tools/upload_media.py content/file.mp4 [...]   or no arguments = every queue item's media not yet uploaded."""
import json, os, sys, urllib.parse, urllib.request, mimetypes
HERE = os.environ.get('CONTENT_DIR') or os.path.expanduser('~/Projects/dishbon-social-content'); REPO = 'talozcode/dishbon-social-content'   # private
tok = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/.config/claude-vault/reference_talozcode_github_pat.env')) if '=' in l)['GITHUB_PAT_TALOZCODE'].strip('\'"')
A = {'Authorization': 'Bearer ' + tok, 'Accept': 'application/vnd.github+json'}
def call(m, u, data=None, h=None):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u, data=data, method=m, headers={**A, **(h or {})}), timeout=1800))
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise SystemExit(f'{m} {u} -> {e.code} {e.read().decode()[:300]}')
rel = call('GET', f'https://api.github.com/repos/{REPO}/releases/tags/content') or call('POST', f'https://api.github.com/repos/{REPO}/releases',
      json.dumps({'tag_name': 'content', 'name': 'content', 'body': 'Media for queue.json (private).'}).encode(), {'Content-Type': 'application/json'})
have = {a['name'] for a in rel['assets']}
def media_of(x):   # media is one file or a list (carousel); pin_media is Pinterest's own picture
    m = x['media'] if isinstance(x['media'], list) else [x['media']]
    return m + ([x['pin_media']] if x.get('pin_media') else [])
files = sys.argv[1:] or sorted({m for x in json.load(open(os.path.join(HERE, 'queue.json')))['posts'] for m in media_of(x)})
for f in files:
    p = os.path.join(HERE, f); n = os.path.basename(p)
    if n in have: print('already uploaded:', n); continue
    up = rel['upload_url'].split('{')[0] + '?' + urllib.parse.urlencode({'name': n})
    call('POST', up, open(p, 'rb').read(), {'Content-Type': mimetypes.guess_type(p)[0] or 'application/octet-stream'}); print('uploaded:', n)
