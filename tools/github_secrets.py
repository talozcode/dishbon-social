"""Copy the Dishbon keys from the vault into the GitHub repo's secrets (run on the Mac with a python that has pynacl).
Usage: python3 tools/github_secrets.py [NAME ...]   (no names = all). Prints names only, never values."""
import base64, json, os, sys, urllib.request
from nacl import encoding, public
V = os.path.expanduser('~/.config/claude-vault/'); REPO = 'talozcode/dishbon-social'   # the public engine repo; its secrets stay secret
env = lambda f: {k: v.strip('\'"') for k, v in (l.strip().split('=', 1) for l in open(V + f) if '=' in l and not l.strip().startswith('#'))}
meta, yt, gh = env('dishbon-meta.env'), env('dishbon-youtube.env'), env('reference_talozcode_github_pat.env')
pin_app = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/Projects/Practical tools/video/.env')) if '=' in l and not l.strip().startswith('#'))
S = {'META_TOKEN': meta['META_TOKEN'], 'FB_PAGE_ID': meta['FB_PAGE_ID'], 'IG_USER_ID': meta['IG_USER_ID'],
     'YT_CLIENT_ID': yt['YT_CLIENT_ID'], 'YT_CLIENT_SECRET': yt['YT_CLIENT_SECRET'], 'YT_REFRESH_TOKEN': yt['YT_REFRESH_TOKEN'], 'YT_CHANNEL_ID': yt['YT_CHANNEL_ID'],
     'PINTEREST_APP_ID': pin_app['PINTEREST_APP_ID'], 'PINTEREST_APP_SECRET': pin_app['PINTEREST_APP_SECRET'],
     'PINTEREST_TOKEN_JSON': open(V + 'dishbon-pinterest.json').read(), 'GH_PAT': gh['GITHUB_PAT_TALOZCODE']}
A = {'Authorization': 'Bearer ' + gh['GITHUB_PAT_TALOZCODE'], 'Accept': 'application/vnd.github+json'}
k = json.load(urllib.request.urlopen(urllib.request.Request(f'https://api.github.com/repos/{REPO}/actions/secrets/public-key', headers=A)))
box = public.SealedBox(public.PublicKey(k['key'].encode(), encoding.Base64Encoder()))
for name in (sys.argv[1:] or S):
    enc = base64.b64encode(box.encrypt(S[name].encode())).decode()
    r = urllib.request.urlopen(urllib.request.Request(f'https://api.github.com/repos/{REPO}/actions/secrets/{name}', method='PUT',
        data=json.dumps({'encrypted_value': enc, 'key_id': k['key_id']}).encode(), headers={**A, 'Content-Type': 'application/json'}))
    print(name, r.status)
