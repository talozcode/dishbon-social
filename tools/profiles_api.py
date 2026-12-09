"""Set the Dishbon profiles that an API allows (09/12/2026). Wording approved by Tal 28/11/2026
(Dishbon_Brand_Kit_M2/03-social/README.md bio, 07-guidelines/dishbon-descriptions.md). Images from the M2 brand kit.
YouTube: description, keywords, banner (the profile picture has no API).  Facebook Page: about, description, website, picture, cover.
Usage: python3 tools/profiles_api.py youtube|facebook"""
import json, os, sys, uuid, urllib.request, urllib.parse
V = os.path.expanduser('~/.config/claude-vault/'); KIT = os.path.expanduser('~/Projects/Dishbon/Dishbon_Brand_Kit_M2/03-social/')
env = lambda f: dict(l.strip().split('=', 1) for l in open(V + f) if '=' in l and not l.startswith('#'))
BIO = 'Know what every dish costs you, even when vendor prices change. For restaurants, cafes, bakeries, caterers and food trucks.'
MEDIUM = ('Dishbon turns your vendor invoices into up-to-date dish costs, prices and money decisions. Add one invoice and it updates every '
          'dish that uses those items, then tells you which prices to raise. It also tracks what vendors owe you, orders, stock counts and '
          'waste. Recipe costing stays free.')
SITE = 'https://dishbon.com'
def req(method, url, data=None, headers=None):
    try: return json.load(urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers or {}), timeout=300))
    except urllib.error.HTTPError as e: return {'error': f'{e.code} {e.read().decode()[:400]}'}
def multipart(fields, fname, path):
    b = uuid.uuid4().hex; out = b''
    for k, v in fields.items(): out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    out += f'--{b}\r\nContent-Disposition: form-data; name="{fname}"; filename="{os.path.basename(path)}"\r\nContent-Type: image/png\r\n\r\n'.encode()
    out += open(path, 'rb').read() + f'\r\n--{b}--\r\n'.encode()
    return out, {'Content-Type': f'multipart/form-data; boundary={b}'}

if sys.argv[1] == 'youtube':
    e = env('dishbon-youtube.env')
    tok = req('POST', 'https://oauth2.googleapis.com/token', urllib.parse.urlencode({'client_id': e['YT_CLIENT_ID'],
          'client_secret': e['YT_CLIENT_SECRET'], 'refresh_token': e['YT_REFRESH_TOKEN'], 'grant_type': 'refresh_token'}).encode())['access_token']
    A = {'Authorization': 'Bearer ' + tok}
    ch = req('GET', 'https://www.googleapis.com/youtube/v3/channels?part=brandingSettings,snippet&mine=true', headers=A)['items'][0]
    assert ch['id'] == e['YT_CHANNEL_ID'], 'not the Dishbon channel'
    b = ch['brandingSettings']; c = b.setdefault('channel', {})
    c['description'] = f'{MEDIUM}\n\nStart free: {SITE}'
    c['keywords'] = ' '.join(f'"{k}"' if ' ' in k else k for k in ['food cost', 'recipe costing', 'restaurant profit', 'menu pricing',
                    'restaurant management', 'invoice', 'cafe', 'bakery', 'food truck', 'catering', 'Dishbon'])
    c['defaultLanguage'] = 'en'; c['country'] = 'US'
    up = req('POST', 'https://www.googleapis.com/upload/youtube/v3/channelBanners/insert?uploadType=media',
             open(KIT + 'banners/dishbon-youtube-banner_2560x1440_light.png', 'rb').read(), {**A, 'Content-Type': 'image/png'})
    if 'url' in up: b.setdefault('image', {})['bannerExternalUrl'] = up['url']
    print('banner:', 'uploaded' if 'url' in up else up)
    r = req('PUT', 'https://www.googleapis.com/youtube/v3/channels?part=brandingSettings', json.dumps({'id': ch['id'], 'brandingSettings': b}).encode(),
            {**A, 'Content-Type': 'application/json'})
    print('channel:', 'updated' if 'error' not in r else r)

if sys.argv[1] == 'facebook':
    e = env('dishbon-meta.env'); G = 'https://graph.facebook.com/v24.0'; P = e['FB_PAGE_ID']
    pt = req('GET', f'{G}/{P}?fields=access_token,name&access_token={e["META_TOKEN"]}')
    assert pt.get('name') == 'Dishbon', 'not the Dishbon Page'; T = pt['access_token']
    r = req('POST', f'{G}/{P}', urllib.parse.urlencode({'about': BIO, 'description': MEDIUM, 'website': SITE, 'access_token': T}).encode())
    print('about/description/website:', r)
    body, h = multipart({'access_token': T}, 'source', KIT + 'profile-picture/dishbon-profile_1080.png')
    print('picture:', req('POST', f'{G}/{P}/picture', body, h))
    body, h = multipart({'access_token': T, 'published': 'false'}, 'source', KIT + 'banners/dishbon-facebook-cover_1640x624_light.png')
    ph = req('POST', f'{G}/{P}/photos', body, h); print('cover photo upload:', 'id' in ph, ph.get('error', ''))
    if 'id' in ph: print('cover:', req('POST', f'{G}/{P}', urllib.parse.urlencode({'cover': ph['id'], 'access_token': T}).encode()))
