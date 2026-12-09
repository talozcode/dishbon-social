"""Keep the Dishbon Pinterest key alive (runs weekly on GitHub, 09/12/2026). Pinterest keys last 30 days.
Renews when under 10 days are left and writes the new key back into the PINTEREST_TOKEN_JSON secret (needs GH_PAT and pynacl).
Env: PINTEREST_TOKEN_JSON, PINTEREST_APP_ID, PINTEREST_APP_SECRET, GH_PAT, GITHUB_REPOSITORY. FORCE=1 renews now. Prints no secrets."""
import base64, json, os, sys, time, urllib.parse, urllib.request
d = json.loads(os.environ['PINTEREST_TOKEN_JSON'])
left = d['expires_at'] / 1000 - time.time(); rleft = d.get('refresh_expires_at', 0) / 1000 - time.time()
print(f'key: {left / 86400:.1f} days left; renewal key: {rleft / 86400:.1f} days left')
if rleft < 14 * 86400: print('WARNING: renewal key ends soon; sign in again on the Mac (auth/pinterest_auth.mjs), then run tools/github_secrets.py')
if left > 10 * 86400 and os.environ.get('FORCE') != '1': print('no renewal needed'); sys.exit(0)
basic = base64.b64encode(f"{os.environ['PINTEREST_APP_ID']}:{os.environ['PINTEREST_APP_SECRET']}".encode()).decode()
r = json.load(urllib.request.urlopen(urllib.request.Request('https://api.pinterest.com/v5/oauth/token',
    data=urllib.parse.urlencode({'grant_type': 'refresh_token', 'refresh_token': d['refresh_token']}).encode(),
    headers={'Authorization': 'Basic ' + basic, 'Content-Type': 'application/x-www-form-urlencoded'}), timeout=60))
now = time.time() * 1000
d.update(access_token=r['access_token'], expires_at=now + r['expires_in'] * 1000)
if r.get('refresh_token'): d.update(refresh_token=r['refresh_token'], refresh_expires_at=now + r.get('refresh_token_expires_in', 0) * 1000)
from nacl import encoding, public
repo = os.environ['GITHUB_REPOSITORY']; A = {'Authorization': 'Bearer ' + os.environ['GH_PAT'], 'Accept': 'application/vnd.github+json'}
k = json.load(urllib.request.urlopen(urllib.request.Request(f'https://api.github.com/repos/{repo}/actions/secrets/public-key', headers=A)))
box = public.SealedBox(public.PublicKey(k['key'].encode(), encoding.Base64Encoder()))
enc = base64.b64encode(box.encrypt(json.dumps(d).encode())).decode()
urllib.request.urlopen(urllib.request.Request(f'https://api.github.com/repos/{repo}/actions/secrets/PINTEREST_TOKEN_JSON', method='PUT',
    data=json.dumps({'encrypted_value': enc, 'key_id': k['key_id']}).encode(), headers={**A, 'Content-Type': 'application/json'}))
print(f'renewed: key now {r["expires_in"] / 86400:.0f} days; new renewal key: {bool(r.get("refresh_token"))}')
