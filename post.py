"""Dishbon auto-posting (09/12/2026). Posts due, APPROVED items from queue.json to Instagram, Facebook, YouTube and Pinterest.

  python3 post.py              post everything due now (UTC), at most MAX_POSTS items per run
  python3 post.py --dry-run    check keys, accounts, files and text limits; print the plan; post nothing
  python3 post.py --test ID    post item ID to PRIVATE places only: YouTube unlisted, Facebook unpublished,
                               Instagram container made and processed but not published, Pinterest secret test board
  add --only instagram,facebook to limit platforms

Media: "media" is one file (picture or video) or a list of 2 to 10 pictures (an Instagram carousel, a Facebook multi-photo
post). "pin_media" is an optional own picture for Pinterest (pins are 2:3, feed posts 4:5).

Rules (Tal): nothing posts unless the item has "approved": true (Tal approves the wording), and nothing at all posts before
POSTING_STARTS (Tal 25/12/2026: posting starts on launch day, January 15, 2027, everything together). Each platform is logged on its own
in posted.json, so a failed platform is retried next run and a done one is never posted twice. Before posting, every platform's
account is checked to be Dishbon's; a wrong account stops that platform.
Keys live in ~/.config/claude-vault (dishbon-meta.env, dishbon-youtube.env, dishbon-pinterest.json); env vars override (for CI).
Standard library only."""
import base64, json, mimetypes, os, sys, time, uuid, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

# Code lives in the PUBLIC repo dishbon-social; queue, captions, posting log and media live in the PRIVATE repo
# dishbon-social-content (CONTENT_DIR; on the Mac ~/Projects/dishbon-social-content).
HERE = os.environ.get('CONTENT_DIR') or os.path.expanduser('~/Projects/dishbon-social-content')
CI = os.environ.get('GITHUB_ACTIONS') == 'true'   # public logs: no captions, times, media names or links
VAULT = os.path.expanduser('~/.config/claude-vault/')
G = 'https://graph.facebook.com/v24.0'
MAX_POSTS = int(os.environ.get('MAX_POSTS', '1'))
LIMITS = {'instagram_caption': 2200, 'instagram_hashtags': 5, 'youtube_title': 100, 'youtube_description': 5000,
          'pinterest_title': 100, 'pinterest_description': 500}
POSTING_STARTS = '2027-01-15 08:00'   # UTC = midnight Jan 15 on the US west coast. Tal 25/12/2026. Test posts are not held.
TEST_BOARD = 'Dishbon test'   # SECRET board, made by hand 09/12/2026
EXPECT = {'fb_page_name': 'Dishbon', 'ig_username': 'dishbonapp', 'pinterest': 'dishbon'}   # account guards

args = sys.argv[1:]
DRY, TEST = '--dry-run' in args, '--test' in args
TEST_ID = args[args.index('--test') + 1] if TEST else None
ONLY = set(args[args.index('--only') + 1].split(',')) if '--only' in args else None

def log(*a): print(datetime.now(timezone.utc).strftime('%H:%M:%S'), *a, flush=True)
def load(f, d):
    p = os.path.join(HERE, f); return json.load(open(p)) if os.path.exists(p) else d
def save(f, d):
    p = os.path.join(HERE, f); tmp = p + '.tmp'; json.dump(d, open(tmp, 'w'), indent=2, ensure_ascii=False); os.replace(tmp, p)
def envfile(name):
    p = VAULT + name
    return dict(l.strip().split('=', 1) for l in open(p) if '=' in l and not l.startswith('#')) if os.path.exists(p) else {}

class Fail(Exception): pass
def http(method, url, data=None, headers=None, timeout=600):
    if isinstance(data, dict): data = urllib.parse.urlencode(data).encode()
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers or {}), timeout=timeout)
        body = r.read(); return (json.loads(body) if body.strip() else {}), r.headers
    except urllib.error.HTTPError as e:
        raise Fail(f'{method} {url.split("?")[0]} -> {e.code} {e.read().decode(errors="replace")[:500]}')
def j(method, url, data=None, headers=None, timeout=600): return http(method, url, data, headers, timeout)[0]
def multipart(fields, files):
    b = uuid.uuid4().hex; out = b''
    for k, v in fields.items(): out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, path in files.items():
        ct = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{os.path.basename(path)}"\r\nContent-Type: {ct}\r\n\r\n'.encode()
        out += open(path, 'rb').read() + b'\r\n'
    return out + f'--{b}--\r\n'.encode(), {'Content-Type': f'multipart/form-data; boundary={b}'}

# ---------- text ----------
def tags(item, n=None):
    t = [x.lstrip('#') for x in item.get('hashtags', [])]; return t[:n] if n else t
def ig_caption(item):
    c = item['caption'].strip()
    if item.get('link'): c += '\n\nLink in bio: dishbon.com'
    if tags(item): c += '\n\n' + ' '.join('#' + t for t in tags(item, LIMITS['instagram_hashtags']))
    return c
def fb_message(item):
    c = item['caption'].strip()
    if item.get('link'): c += f"\n\n{item['link']}"
    return c
def yt_title(item): return (item.get('title') or item['caption'].split('\n')[0])[:LIMITS['youtube_title']]
def yt_description(item):
    d = (item.get('description') or item['caption']).strip()
    if item.get('link'): d += f"\n\nStart free: {item['link']}"
    if tags(item): d += '\n\n' + ' '.join('#' + t for t in tags(item, 3))
    return d[:LIMITS['youtube_description']]
def pin_title(item): return (item.get('title') or item['caption'].split('\n')[0])[:LIMITS['pinterest_title']]
def pin_description(item): return (item.get('description') or item['caption']).strip()[:LIMITS['pinterest_description']]

def media_list(item, platform=None):
    """The files one platform gets. Pinterest takes pin_media when the item has one."""
    m = item.get('pin_media') if platform == 'pinterest' and item.get('pin_media') else item.get('media')
    return m if isinstance(m, list) else ([m] if m else [])
def all_media(item):
    out = media_list(item)
    if item.get('pin_media'): out = out + media_list(item, 'pinterest')
    return out

def check_item(item):
    """Problems that stop an item before anything is sent."""
    p = []
    for k in ('id', 'at', 'media', 'caption', 'platforms'):
        if not item.get(k): p.append(f'missing {k}')
    if p: return p
    for m in all_media(item):
        if not os.path.exists(os.path.join(HERE, m)): p.append(f'media not found: {m}')
    if item['at'] < POSTING_STARTS: p.append(f'time {item["at"]} UTC is before posting starts ({POSTING_STARTS} UTC)')
    many = isinstance(item['media'], list)
    if many and not 2 <= len(item['media']) <= 10: p.append('a carousel takes 2 to 10 pictures')
    if many and any(os.path.splitext(m)[1].lower() in ('.mp4', '.mov', '.m4v') for m in item['media']): p.append('a carousel takes pictures only')
    if 'pinterest' in item['platforms'] and len(media_list(item, 'pinterest')) != 1: p.append('Pinterest takes one picture or video: add pin_media')
    for pl in item['platforms']:
        if pl not in POSTERS: p.append(f'no poster for "{pl}" (LinkedIn is posted by hand)')
    if 'DRAFT' in json.dumps(item): p.append('text still marked DRAFT')
    if len(ig_caption(item)) > LIMITS['instagram_caption']: p.append('Instagram caption too long')
    if 'youtube' in item['platforms'] and not is_video(item): p.append('YouTube needs a video')
    if 'pinterest' in item['platforms'] and not item.get('board'): p.append('Pinterest needs a board')
    if item.get('title') and len(item['title']) > 100: p.append('title over 100 characters (YouTube and Pinterest)')
    return p
def is_video(item, platform=None):
    m = media_list(item, platform)
    return len(m) == 1 and os.path.splitext(m[0])[1].lower() in ('.mp4', '.mov', '.m4v')

# ---------- Meta (Instagram + Facebook) ----------
_meta = {}
def meta():
    if not _meta:
        e = envfile('dishbon-meta.env'); T = os.environ.get('META_TOKEN') or e['META_TOKEN']
        page = os.environ.get('FB_PAGE_ID') or e['FB_PAGE_ID']; ig = os.environ.get('IG_USER_ID') or e['IG_USER_ID']
        p = j('GET', f'{G}/{page}?' + urllib.parse.urlencode({'fields': 'name,access_token,instagram_business_account{username}', 'access_token': T}))
        if p.get('name') != EXPECT['fb_page_name']: raise Fail(f'Facebook Page is "{p.get("name")}", not Dishbon')
        u = (p.get('instagram_business_account') or {})
        if u.get('id') != ig or u.get('username') != EXPECT['ig_username']: raise Fail(f'Instagram account is {u}, not dishbonapp')
        _meta.update(T=T, page=page, ig=ig, page_token=p['access_token'])
    return _meta

def fb_post(item, paths, test):
    m = meta(); published = 'false' if test else 'true'; path = paths[0]
    if len(paths) > 1:   # multi-photo post: each photo uploaded unpublished, then one post holding them all
        ids = []
        for f in paths:
            body, h = multipart({'access_token': m['page_token'], 'published': 'false'}, {'source': f})
            ids.append(j('POST', f'{G}/{m["page"]}/photos', body, h)['id'])
        data = {'message': fb_message(item), 'published': published, 'access_token': m['page_token']}
        for i, x in enumerate(ids): data[f'attached_media[{i}]'] = json.dumps({'media_fbid': x})
        r = j('POST', f'{G}/{m["page"]}/feed', data)
        return {'id': r['id'], 'url': f'https://www.facebook.com/{r["id"]}', 'photos': ids}
    if is_video(item):
        body, h = multipart({'access_token': m['page_token'], 'description': fb_message(item), 'title': yt_title(item),
                             'published': published}, {'source': path})
        r = j('POST', f'https://graph-video.facebook.com/v24.0/{m["page"]}/videos', body, h, timeout=1800)
        return {'id': r['id'], 'url': f'https://www.facebook.com/{m["page"]}/videos/{r["id"]}'}
    body, h = multipart({'access_token': m['page_token'], 'message': fb_message(item), 'published': published}, {'source': path})
    r = j('POST', f'{G}/{m["page"]}/photos', body, h)
    return {'id': r.get('post_id') or r['id'], 'url': f'https://www.facebook.com/{r.get("post_id") or r["id"]}'}

def ig_wait(cid, T):
    for _ in range(120):
        st = j('GET', f'{G}/{cid}?' + urllib.parse.urlencode({'fields': 'status_code,status', 'access_token': T}))
        if st.get('status_code') == 'FINISHED': return
        if st.get('status_code') in ('ERROR', 'EXPIRED'): raise Fail(f'Instagram processing failed: {st}')
        time.sleep(10)
    raise Fail('Instagram processing took over 20 minutes')

def ig_image_url(path):
    """A picture needs a public link: Meta's own copy, from an unpublished, temporary photo on the Dishbon Page."""
    m = meta()
    body, h = multipart({'access_token': m['page_token'], 'published': 'false', 'temporary': 'true'}, {'source': path})
    ph = j('POST', f'{G}/{m["page"]}/photos', body, h)
    return j('GET', f'{G}/{ph["id"]}?' + urllib.parse.urlencode({'fields': 'images', 'access_token': m['page_token']}))['images'][0]['source']

def ig_post(item, paths, test):
    m = meta(); T = m['T']; path = paths[0]
    kind = item.get('ig_kind', 'carousel' if len(paths) > 1 else 'reel' if is_video(item) else 'feed')
    if len(paths) > 1:   # carousel: one child per picture, then the carousel itself carries the caption
        kids = []
        for f in paths:
            k = j('POST', f'{G}/{m["ig"]}/media', {'image_url': ig_image_url(f), 'is_carousel_item': 'true', 'access_token': T})
            ig_wait(k['id'], T); kids.append(k['id'])
        c = j('POST', f'{G}/{m["ig"]}/media', {'media_type': 'CAROUSEL', 'children': ','.join(kids),
                                                'caption': ig_caption(item), 'access_token': T})
    elif is_video(item):   # direct (resumable) upload: no public link needed
        params = {'media_type': 'STORIES' if kind == 'story' else 'REELS', 'upload_type': 'resumable', 'access_token': T}
        if kind != 'story': params.update(caption=ig_caption(item), share_to_feed='true')
        if item.get('cover_ms') is not None: params['thumb_offset'] = str(item['cover_ms'])
        c = j('POST', f'{G}/{m["ig"]}/media', params)
        size = os.path.getsize(path)
        r = j('POST', f'https://rupload.facebook.com/ig-api-upload/v24.0/{c["id"]}', open(path, 'rb').read(),
              {'Authorization': f'OAuth {T}', 'offset': '0', 'file_size': str(size)}, timeout=1800)
        if not r.get('success'): raise Fail(f'Instagram upload failed: {r}')
    else:
        params = {'image_url': ig_image_url(path), 'access_token': T}
        if kind == 'story': params['media_type'] = 'STORIES'
        else: params['caption'] = ig_caption(item)
        c = j('POST', f'{G}/{m["ig"]}/media', params)
    ig_wait(c['id'], T)
    if test: return {'id': c['id'], 'url': '(test: container ready, not published)'}
    pub = j('POST', f'{G}/{m["ig"]}/media_publish', {'creation_id': c['id'], 'access_token': T})
    link = j('GET', f'{G}/{pub["id"]}?' + urllib.parse.urlencode({'fields': 'permalink', 'access_token': T})).get('permalink')
    return {'id': pub['id'], 'url': link}

# ---------- YouTube ----------
def yt_post(item, paths, test):
    path = paths[0]
    e = envfile('dishbon-youtube.env'); g = lambda k: os.environ.get(k) or e[k]
    tok = j('POST', 'https://oauth2.googleapis.com/token', {'client_id': g('YT_CLIENT_ID'), 'client_secret': g('YT_CLIENT_SECRET'),
            'refresh_token': g('YT_REFRESH_TOKEN'), 'grant_type': 'refresh_token'})['access_token']
    A = {'Authorization': 'Bearer ' + tok}
    ch = j('GET', 'https://www.googleapis.com/youtube/v3/channels?part=id&mine=true', headers=A).get('items', [{}])[0]
    if ch.get('id') != g('YT_CHANNEL_ID'): raise Fail(f'YouTube channel is {ch.get("id")}, not Dishbon')
    privacy = 'unlisted' if test else item.get('youtube_privacy', 'public')
    meta_ = {'snippet': {'title': yt_title(item), 'description': yt_description(item), 'tags': tags(item) + ['Dishbon'],
                         'categoryId': '28', 'defaultLanguage': 'en'},
             'status': {'privacyStatus': privacy, 'selfDeclaredMadeForKids': False, 'embeddable': True}}
    size = os.path.getsize(path)
    _, h = http('POST', 'https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
                json.dumps(meta_).encode(), {**A, 'Content-Type': 'application/json; charset=UTF-8',
                'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)})
    v = j('PUT', h['Location'], open(path, 'rb').read(), {'Content-Type': 'video/mp4'}, timeout=3600)
    st = j('GET', f'https://www.googleapis.com/youtube/v3/videos?part=status&id={v["id"]}', headers=A)['items'][0]['status']
    if st['privacyStatus'] != privacy: raise Fail(f'YouTube set {st["privacyStatus"]}, asked {privacy}')
    return {'id': v['id'], 'url': f'https://youtube.com/watch?v={v["id"]}', 'privacy': privacy}

# ---------- Pinterest ----------
def pin_token():
    """The key comes from PINTEREST_TOKEN_JSON (GitHub secret) or the vault. Renewal is NOT done here:
    tools/pinterest_keepalive.py renews it weekly on GitHub and stores the new key back in the secret."""
    raw = os.environ.get('PINTEREST_TOKEN_JSON') or open(VAULT + 'dishbon-pinterest.json').read()
    d = json.loads(raw); left = d['expires_at'] / 1000 - time.time()
    if left < 0: raise Fail('Pinterest key expired: run the Pinterest keep-alive workflow, or sign in again (auth/pinterest_auth.mjs)')
    if left < 5 * 86400: log(f'pinterest: WARNING key expires in {left / 86400:.1f} days')
    return d['access_token']

def pin_board(A, name):
    boards = j('GET', 'https://api.pinterest.com/v5/boards?page_size=100&privacy=ALL', headers=A).get('items', [])
    b = next((x for x in boards if x['name'].lower() == name.lower()), None)
    if not b: raise Fail(f'Pinterest board "{name}" not found' + (' (make it once by hand as a SECRET board: the API may not create secret boards)' if name == TEST_BOARD else ''))
    if name == TEST_BOARD and b.get('privacy') != 'SECRET': raise Fail(f'"{TEST_BOARD}" must be a SECRET board')
    return b['id']

def pin_post(item, paths, test):
    path = paths[0]
    A = {'Authorization': 'Bearer ' + pin_token()}
    me = j('GET', 'https://api.pinterest.com/v5/user_account', headers=A)
    if EXPECT['pinterest'] not in (me.get('username', '') + me.get('business_name', '')).lower(): raise Fail(f'Pinterest account is {me.get("username")}, not Dishbon')
    board = pin_board(A, TEST_BOARD if test else item['board'])
    pin = {'board_id': board, 'title': pin_title(item), 'description': pin_description(item)}
    if item.get('link'): pin['link'] = item['link']
    if is_video(item, 'pinterest'):
        mr = j('POST', 'https://api.pinterest.com/v5/media', json.dumps({'media_type': 'video'}).encode(), {**A, 'Content-Type': 'application/json'})
        body, h = multipart(mr['upload_parameters'], {'file': path})
        http('POST', mr['upload_url'], body, h, timeout=1800)
        for _ in range(90):
            st = j('GET', f'https://api.pinterest.com/v5/media/{mr["media_id"]}', headers=A)
            if st.get('status') == 'succeeded': break
            if st.get('status') == 'failed': raise Fail('Pinterest video processing failed')
            time.sleep(10)
        else: raise Fail('Pinterest video processing took over 15 minutes')
        pin['media_source'] = {'source_type': 'video_id', 'media_id': mr['media_id'], 'cover_image_key_frame_time': int((item.get('cover_ms') or 1000) // 1000)}
    else:
        pin['media_source'] = {'source_type': 'image_base64', 'content_type': mimetypes.guess_type(path)[0] or 'image/png',
                               'data': base64.b64encode(open(path, 'rb').read()).decode()}
    r = j('POST', 'https://api.pinterest.com/v5/pins', json.dumps(pin).encode(), {**A, 'Content-Type': 'application/json'})
    return {'id': r['id'], 'url': f'https://www.pinterest.com/pin/{r["id"]}/'}

def ensure_media(item):
    missing = [os.path.join(HERE, m) for m in all_media(item) if not os.path.exists(os.path.join(HERE, m))]
    repo, token = os.environ.get('CONTENT_REPO'), os.environ.get('GH_PAT')
    if not (missing and repo and token): return
    A = {'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json'}
    rel = j('GET', f'https://api.github.com/repos/{repo}/releases/tags/content', headers=A)
    for path in missing:
        asset = next((a for a in rel.get('assets', []) if a['name'] == os.path.basename(path)), None)
        if not asset: continue
        data = urllib.request.urlopen(urllib.request.Request(asset['url'], headers={**A, 'Accept': 'application/octet-stream'}), timeout=900).read()
        os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(data)
    log(item['id'], 'media downloaded')

POSTERS = {'instagram': ig_post, 'facebook': fb_post, 'youtube': yt_post, 'pinterest': pin_post}

# ---------- run ----------
def main():
    queue = load('queue.json', {'posts': []})['posts']; posted = load('posted.json', {})
    now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')
    if not TEST and not DRY and now < POSTING_STARTS:
        log(f'posting starts {POSTING_STARTS} UTC (Tal 25/12/2026): nothing posts before then'); return 0
    if TEST:
        items = [x for x in queue if x['id'] == TEST_ID]
        if not items: raise SystemExit(f'no item {TEST_ID} in queue.json')
    else:
        items = [x for x in queue if x.get('approved') is True and x.get('at', '9999') <= now
                 and any(p not in posted.get(x['id'], {}) for p in x.get('platforms', []))]
        if DRY: items = [x for x in queue]
    if not items: log('nothing due'); return 0
    failures = 0; done_items = 0
    for item in items:
        if not TEST and not DRY and done_items >= MAX_POSTS: break
        if not DRY or CI:   # on GitHub the media comes from the private content repo's release
            try: ensure_media(item)
            except Exception as e: log(item.get('id'), 'media download failed:', e)
        problems = check_item(item)
        if not DRY and not TEST and item.get('approved') is not True: problems.append('not approved by Tal')
        plats = [p for p in item.get('platforms', []) if (not ONLY or p in ONLY)]
        if DRY:
            state = 'APPROVED' if item.get('approved') is True else 'waiting for Tal'
            if CI: log(f"{item.get('id')}  {state}  " + ('OK' if not problems else f'{len(problems)} problem(s), run the dry run on the Mac'))
            else: log(f"{item.get('id')}  at {item.get('at')} UTC  {state}  -> {', '.join(plats)}  " + ('OK' if not problems else 'PROBLEMS: ' + '; '.join(problems)))
            continue
        if TEST: problems = [x for x in problems if 'before posting starts' not in x]   # tests go to private places
        if problems: log(item.get('id'), 'skipped:', f'{len(problems)} problem(s)' if CI else '; '.join(problems)); failures += 1; continue
        rec = posted.setdefault(item['id'], {}) if not TEST else {}
        for p in plats:
            if p in rec: continue
            try:
                paths = [os.path.join(HERE, m) for m in media_list(item, p)]
                r = POSTERS[p](item, paths, TEST); r['at'] = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
                log(f'{item["id"]} {p}: {"TEST " if TEST else ""}ok' + ('' if CI else f' {r.get("url")}'))
                if TEST:
                    tl = load('logs/test-results.json', []); tl.append({'item': item['id'], 'platform': p, **r}); save('logs/test-results.json', tl)
                else:
                    rec[p] = r; save('posted.json', posted)
            except Exception as e:
                failures += 1; log(f'{item["id"]} {p}: FAILED {e}')
        done_items += 1
    if DRY:   # check every key and account without posting
        for name, fn in (('meta (Instagram + Facebook)', meta), ('pinterest', lambda: pin_token())):
            try: fn(); log(f'{name}: key and account OK')
            except Exception as e: log(f'{name}: PROBLEM {e}'); failures += 1
        try:
            e = envfile('dishbon-youtube.env'); g = lambda k: os.environ.get(k) or e[k]
            j('POST', 'https://oauth2.googleapis.com/token', {'client_id': g('YT_CLIENT_ID'), 'client_secret': g('YT_CLIENT_SECRET'),
              'refresh_token': g('YT_REFRESH_TOKEN'), 'grant_type': 'refresh_token'}); log('youtube: key OK')
        except Exception as ex: log(f'youtube: PROBLEM {ex}'); failures += 1
    return 1 if failures else 0

if __name__ == '__main__':
    sys.exit(main())
