"""One-time YouTube sign-in for the Dishbon channel (09/12/2026, copied from calm-jellyfish-reels). Run on the Mac: python3 auth/youtube_auth.py. Sign in as hello@dishbon.com.
Reads the OAuth client from ~/.config/claude-vault/dishbon-youtube-client.json, opens Google's sign-in in the browser,
catches the answer on 127.0.0.1, and saves the refresh token to ~/.config/claude-vault/dishbon-youtube.env (chmod 600).
Nothing secret is printed or written anywhere else. Standard library only."""
import base64, hashlib, http.server, json, os, secrets, socket, subprocess, urllib.parse, urllib.request
VAULT = os.path.expanduser('~/.config/claude-vault')
c = json.load(open(os.path.join(VAULT, 'dishbon-youtube-client.json')))['installed']
SCOPES = 'https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/youtube.force-ssl'
s = socket.socket(); s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]; s.close()
redirect = f'http://127.0.0.1:{port}/'
verifier = secrets.token_urlsafe(64); state = secrets.token_urlsafe(16)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode({
    'client_id': c['client_id'], 'redirect_uri': redirect, 'response_type': 'code', 'scope': SCOPES,
    'access_type': 'offline', 'prompt': 'consent', 'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256'})
got = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        if 'code' in q or 'error' in q: got.update(q)
        self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
        ok = 'code' in q and q.get('state') == state
        self.wfile.write(('<p style="font:20px system-ui;margin:40px">' + ('Done. Dishbon can now post to YouTube. You can close this tab.' if ok else 'Sign-in did not finish. Please go back to Claude.') + '</p>').encode())
    def log_message(self, *a): pass
srv = http.server.HTTPServer(('127.0.0.1', port), H)
subprocess.run(['open', url])
print('Opened the Google sign-in in the browser; waiting...', flush=True)
while not got: srv.handle_request()
if got.get('state') != state or 'code' not in got: raise SystemExit('sign-in failed: ' + got.get('error', 'state mismatch'))
tok = json.load(urllib.request.urlopen(urllib.request.Request('https://oauth2.googleapis.com/token', data=urllib.parse.urlencode({
    'code': got['code'], 'client_id': c['client_id'], 'client_secret': c['client_secret'], 'redirect_uri': redirect,
    'grant_type': 'authorization_code', 'code_verifier': verifier}).encode())))
if 'refresh_token' not in tok: raise SystemExit('no refresh token returned')
# which channel did we get?
ch = json.load(urllib.request.urlopen(urllib.request.Request('https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true',
    headers={'Authorization': 'Bearer ' + tok['access_token']})))
items = ch.get('items', [])
name = items[0]['snippet']['title'] if items else '(no channel)'
handle = items[0]['snippet'].get('customUrl', '') if items else ''
cid = items[0]['id'] if items else ''
if 'dishbon' not in (name + handle).lower():
    raise SystemExit(f'signed in to "{name} {handle}", not the Dishbon channel. Nothing saved. Run again and pick the Dishbon channel.')
path = os.path.join(VAULT, 'dishbon-youtube.env')
with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
    f.write(f"YT_CLIENT_ID={c['client_id']}\nYT_CLIENT_SECRET={c['client_secret']}\nYT_REFRESH_TOKEN={tok['refresh_token']}\nYT_CHANNEL_ID={cid}\n")
print(f'saved {path}; channel: {name} {handle} {cid}')
