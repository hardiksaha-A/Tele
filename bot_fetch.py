#!/usr/bin/env python3
"""Add new videos from a Telegram channel to the site folder, using a bot that is an admin of the channel.

Runs inside GitHub Actions. Needs BOT_TOKEN. CHANNEL (channel id or username) tells it which channel to trust.
Telegram bots can only download files up to 20 MB, and only see posts made after they became admin.
"""
import argparse, json, os, shutil, sys, tempfile, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studyshelf_tools as T

API = os.environ.get('TG_API', 'https://api.telegram.org')
TOKEN = os.environ.get('BOT_TOKEN', '').strip()
LIMIT = 20 * T.MB


def call(method, **params):
    url = f'{API}/bot{TOKEN}/{method}?' + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = json.load(r)
    except Exception as e:  # never print the URL, it holds the token
        sys.exit(f'Telegram request "{method}" failed ({type(e).__name__}). Check that BOT_TOKEN is correct.')
    if not data.get('ok'):
        sys.exit(f'Telegram refused "{method}": {data.get("description")}')
    return data['result']


def download(path, dst):
    try:
        with urllib.request.urlopen(f'{API}/file/bot{TOKEN}/{path}', timeout=300) as r, open(dst, 'wb') as f:
            shutil.copyfileobj(r, f)
        return True
    except Exception as e:
        print(f'  download failed ({type(e).__name__})')
        return False


def video_of(post):
    if post.get('animation') or post.get('video_note'):
        return None
    if post.get('video'):
        return post['video']
    doc = post.get('document')
    return doc if doc and str(doc.get('mime_type', '')).startswith('video/') else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--site', required=True)
    ap.add_argument('--fresh', action='store_true', help='remove the sample lessons before adding the first new one')
    ap.add_argument('--max-mb', type=float, default=24)
    o = ap.parse_args()
    if not TOKEN:
        sys.exit('BOT_TOKEN is not set. Add it under Settings > Secrets and variables > Actions.')
    channel = os.environ.get('CHANNEL', '').strip().lstrip('@').lower()
    hide = [w.strip() for w in os.environ.get('HIDE', '').split(',') if w.strip()]
    site = Path(o.site)

    updates = call('getUpdates', limit=100, timeout=0, allowed_updates=json.dumps(['channel_post', 'message']))
    print(f'{len(updates)} new update(s) waiting')
    if not updates:
        return
    posts = [(u['update_id'], u.get('channel_post') or u.get('message')) for u in updates]

    if not channel:
        # Anyone can add a public bot to their own group, so the site must know which channel to trust.
        ids = sorted({str(p['chat']['id']) for _, p in posts if p})
        print('CHANNEL is not set yet. Chats that posted to the bot have these ids: ' + ', '.join(ids))
        print('Put your channel id in the CHANNEL secret and run again. Nothing was changed.')
        return

    def mine(p):
        return bool(p) and channel in (str(p['chat']['id']).lower(), str(p['chat'].get('username', '')).lower())

    ns = SimpleNamespace(hide=hide, max_mb=o.max_mb, clip_minutes=0)
    state, added, fresh, work = {'imported': []}, 0, o.fresh, Path(tempfile.mkdtemp())
    for _, p in posts:
        v = video_of(p) if mine(p) else None
        if not v:
            continue
        mid = p['message_id']
        print(f'Post {mid}')
        if (v.get('file_size') or 0) > LIMIT:
            print('  skipped: bigger than 20 MB, which Telegram bots cannot download')
            continue
        info = call('getFile', file_id=v['file_id'])
        tmp = work / str(mid)
        if not download(info['file_path'], tmp):
            continue
        if fresh:
            T.save_json(site / 'videos.json', [])
            T.save_json(site / 'courses.json', [])
            for f in (site / 'videos').glob('*'):
                f.unlink()
            fresh = False
        when = datetime.fromtimestamp(p['date'], timezone.utc).strftime('%Y-%m-%d')
        added += T.add_lesson(site, f"{p['chat']['id']}:{mid}", mid, when, p.get('caption', ''), tmp, ns, state)
    # Tell Telegram these updates are handled, so they are not delivered again
    call('getUpdates', offset=max(u['update_id'] for u in updates) + 1, limit=1, timeout=0)
    print(f'Done. {added} lesson(s) added.')


if __name__ == '__main__':
    main()
