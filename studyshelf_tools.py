#!/usr/bin/env python3
"""StudyShelf tools: bring videos from a Telegram channel into the website folder.

  python studyshelf_tools.py fetch CHANNEL --site ../site      (downloads with your Telegram login)
  python studyshelf_tools.py import EXPORT_FOLDER --site ../site (reads a Telegram Desktop export)

Needs ffmpeg. 'fetch' also needs: pip install telethon
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / 'state.json'      # private list of imported posts, never put it in the website
WORK = HERE / 'work'
MB = 1024 * 1024
KNOWN_EXAMS = [('jee', 'JEE', 'Engineering entrance'), ('neet', 'NEET', 'Medical entrance'),
               ('upsc', 'UPSC', 'Civil services and more'), ('ssc', 'SSC', 'Staff selection exams')]
URL = re.compile(r'(https?://\S+|\b(?:www\.|t\.me/|telegram\.me/)\S+)', re.I)
HANDLE = re.compile(r'(?<!\w)@\w+')
TAG = re.compile(r'(?<!\w)#(\w+)')
PROMO = re.compile(r'\b(join|subscribe|channel|telegram|whatsapp|follow us|forward|share)\b', re.I)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return default


def save_json(path, data):
    tmp = Path(str(path) + '.tmp')
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


# ---------- captions ----------
def parse_caption(text, n, hide):
    """Return (title, notes, hashtags). Links, @names, promo lines and --hide words are removed."""
    # a line that holds a link or an @name is usually an advert, so the whole line goes
    text = '\n'.join(l for l in (text or '').splitlines() if not URL.search(l) and not HANDLE.search(l))
    for word in hide:
        text = re.sub(re.escape(word), '', text, flags=re.I)
    tags = TAG.findall(text)
    text = TAG.sub('', text)
    lines = [re.sub(r'\s+', ' ', l).strip(' -–—|:•*_~') for l in text.splitlines()]
    lines = [l for l in lines if len(l) > 1 and not PROMO.search(l)]
    return (lines[0] if lines else f'Lesson {n}')[:90], [l[:200] for l in lines[1:6]], tags


def pretty(tag):
    tag = tag.replace('_', ' ').strip()
    return tag.title() if tag.islower() else tag


# ---------- exams, subjects ----------
def find_exam(courses, tag):
    t = tag.lower()
    for e in courses:
        if t in (e['id'].lower(), e['name'].lower()):
            return e
    for i, name, about in KNOWN_EXAMS:
        if t in (i, name.lower()):
            e = {'id': i, 'name': name, 'about': about, 'subjects': []}
            courses.append(e)
            return e
    return None


def place(courses, vid, tags):
    """Exam hashtags choose the exams. The next two hashtags are subject and topic."""
    exams, rest = [], []
    for t in tags:
        e = find_exam(courses, t)
        if e is not None:
            if e not in exams:
                exams.append(e)
        elif t.lower() not in [r.lower() for r in rest]:
            rest.append(t)
    subject = pretty(rest[0]) if rest else 'Lessons'
    topic = pretty(rest[1]) if len(rest) > 1 else 'General'
    if not exams:
        e = next((x for x in courses if x['id'] == 'demo'), None)
        if e is None:
            e = {'id': 'demo', 'name': 'Demo', 'about': 'Sample lessons', 'subjects': []}
            courses.append(e)
        exams = [e]
    for e in exams:
        s = next((x for x in e['subjects'] if x['name'].casefold() == subject.casefold()), None)
        if s is None:
            s = {'name': subject, 'lessons': []}
            e['subjects'].append(s)
        if vid not in s['lessons']:
            s['lessons'].append(vid)
    return subject, topic, [r.lower() for r in rest[2:]]


def prune(courses):
    for e in courses:
        e['subjects'] = [s for s in e['subjects'] if s['lessons']]
    courses[:] = [e for e in courses if e['subjects']]


# ---------- video files ----------
def duration(path):
    r = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(path)])
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def make_video(src, dst, max_mb, clip_s):
    """Copy the video if it fits, otherwise re-encode it smaller. Metadata (titles, tags) is removed."""
    limit = max_mb * MB if max_mb else None
    base = ['ffmpeg', '-v', 'error', '-y', '-i', str(src)] + (['-t', str(clip_s)] if clip_s else [])
    tail = ['-map_metadata', '-1', '-movflags', '+faststart', str(dst)]
    if not clip_s and (limit is None or Path(src).stat().st_size <= limit):
        if run(base + ['-c', 'copy'] + tail).returncode == 0 and (limit is None or dst.stat().st_size <= limit):
            return True, ''
    if limit is None and not clip_s:
        return False, 'ffmpeg could not copy this file'
    dur = duration(src)
    length = min(dur, clip_s) if clip_s and dur else (clip_s or dur)
    enc = ['-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-vf', "scale=-2:'min(480,ih)'",
           '-c:a', 'aac', '-b:a', '64k', '-ac', '2']
    if limit and length:
        kbps = int((limit * 8 * 0.9 / length - 64000) / 1000)
        if kbps < 120:
            return False, f'too long to fit in {max_mb} MB ({int(length / 60)} min). Use --clip-minutes'
        kbps = min(kbps, 1500)
        enc += ['-b:v', f'{kbps}k', '-maxrate', f'{kbps}k', '-bufsize', f'{2 * kbps}k']
    else:
        enc += ['-crf', '30']
    r = run(base + enc + tail)
    if r.returncode != 0:
        return False, 'ffmpeg failed: ' + r.stderr.strip()[-200:]
    if limit and dst.stat().st_size > limit:
        return False, f'still bigger than {max_mb} MB after shrinking. Use --clip-minutes'
    return True, ''


def make_poster(video, dst):
    d = duration(video)
    r = run(['ffmpeg', '-v', 'error', '-y', '-ss', str(min(3, d / 2) if d else 0), '-i', str(video),
             '-frames:v', '1', '-vf', 'scale=480:-2', '-q:v', '5', str(dst)])
    return r.returncode == 0 and dst.exists()


# ---------- adding one lesson ----------
def add_lesson(site, key, msg_id, when, caption, src, o, state):
    videos = load_json(site / 'videos.json', [])
    title, notes, tags = parse_caption(caption, len(videos) + 1, o.hide)
    vid = f'lesson-{msg_id}'
    (site / 'videos').mkdir(parents=True, exist_ok=True)
    dst = site / 'videos' / f'{vid}.mp4'
    ok, why = make_video(Path(src), dst, o.max_mb, int((o.clip_minutes or 0) * 60))
    if not ok:
        dst.unlink(missing_ok=True)
        print(f'  skipped "{title}": {why}')
        return False
    poster = site / 'videos' / f'{vid}.jpg'
    has_poster = make_poster(dst, poster)
    courses = load_json(site / 'courses.json', [])
    subject, topic, extra = place(courses, vid, tags)
    videos = [v for v in videos if v['id'] != vid]
    item = {'id': vid, 'title': title, 'subject': subject, 'topic': topic, 'tags': [subject.lower(), topic.lower()] + extra,
            'date': when[:10], 'video': f'videos/{vid}.mp4', 'notes': notes, 'cover': topic, 'quiz': []}
    if has_poster:
        item['poster'] = f'videos/{vid}.jpg'
    videos.append(item)
    prune(courses)
    save_json(site / 'videos.json', videos)
    save_json(site / 'courses.json', courses)
    state['imported'].append(key)
    save_json(STATE, state)
    print(f'  added "{title}"  ({dst.stat().st_size / MB:.1f} MB)  -> {subject} / {topic}')
    return True


def start(o):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        sys.exit('ffmpeg is needed. Install it from ffmpeg.org, then run this again.')
    site = Path(o.site)
    if not (site / 'index.html').exists():
        sys.exit(f'{site} does not look like the website folder (no index.html).')
    state = load_json(STATE, {'imported': []})
    if o.fresh:
        print('Removing the sample lessons from the site folder...')
        save_json(site / 'videos.json', [])
        save_json(site / 'courses.json', [])
        for f in (site / 'videos').glob('*'):
            f.unlink()
        state = {'imported': []}
        save_json(STATE, state)
    return site, state


def finish(added):
    print(f'\nDone. {added} lesson(s) added.')
    if added:
        print('Open the site and watch each video. Look for the channel name in the picture or watermark,')
        print('because this tool cannot remove text that is part of the video itself.')


# ---------- command: import (Telegram Desktop export) ----------
def flat(text):
    if isinstance(text, list):
        return ''.join(x if isinstance(x, str) else x.get('text', '') for x in text)
    return text or ''


def cmd_import(o):
    site, state = start(o)
    folder = Path(o.folder)
    data = load_json(folder / 'result.json', None)
    if data is None:
        sys.exit('result.json was not found in that folder. Choose JSON as the export format.')
    if 'messages' not in data:
        sys.exit('This export holds several chats. Export only the one channel, so no other chats are read.')
    chat, added = str(data.get('id', 'export')), 0
    for m in sorted(data['messages'], key=lambda m: m.get('id', 0), reverse=True):
        if added >= o.count:
            break
        is_video = m.get('media_type') == 'video_file' or (
            str(m.get('mime_type', '')).startswith('video/') and m.get('media_type') not in ('animation', 'video_message', 'sticker'))
        name = m.get('file', '')
        path = folder / name
        key = f"{chat}:{m.get('id')}"
        if not is_video or not name or name.startswith('(') or not path.is_file() or key in state['imported']:
            continue
        print(f"Post {m['id']}")
        added += add_lesson(site, key, m['id'], str(m.get('date', ''))[:10] or '2026-01-01', flat(m.get('text')), path, o, state)
    finish(added)


# ---------- command: fetch (Telethon) ----------
def cmd_fetch(o):
    try:
        from telethon.sync import TelegramClient
    except ImportError:
        sys.exit('Install Telethon first:  pip install telethon')
    if not (os.environ.get('TG_API_ID') and os.environ.get('TG_API_HASH')):
        sys.exit('Set TG_API_ID and TG_API_HASH first. Get them at my.telegram.org. See README.md.')
    site, state = start(o)
    WORK.mkdir(exist_ok=True)
    added = 0
    # The first run asks for the phone number and the login code. The session file stays in this folder.
    with TelegramClient(str(HERE / 'login'), int(os.environ['TG_API_ID']), os.environ['TG_API_HASH']) as client:
        channel = int(o.channel) if o.channel.lstrip('-').isdigit() else o.channel
        entity = client.get_entity(channel)
        for msg in client.iter_messages(entity, limit=o.scan):
            if added >= o.count:
                break
            if not msg.video or msg.gif or msg.video_note:
                continue
            key = f'{entity.id}:{msg.id}'
            if key in state['imported']:
                continue
            size = (msg.file.size or 0) if msg.file else 0
            print(f'Post {msg.id} ({size / MB:.0f} MB)')
            if o.max_download_mb and size > o.max_download_mb * MB:
                print(f'  skipped: bigger than --max-download-mb {o.max_download_mb}')
                continue
            tmp = client.download_media(msg, file=str(WORK / str(msg.id)),
                                        progress_callback=lambda got, total: print(f'\r  downloading {got * 100 // max(total, 1)}%', end='', flush=True))
            print()
            if not tmp:
                continue
            try:
                added += add_lesson(site, key, msg.id, msg.date.strftime('%Y-%m-%d'), msg.message or '', tmp, o, state)
            finally:
                Path(tmp).unlink(missing_ok=True)
    finish(added)


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--site', required=True, help='the website folder (contains index.html)')
    common.add_argument('--count', type=int, default=5, help='how many videos to add (default 5)')
    common.add_argument('--max-mb', type=float, default=24, help='largest video file in MB. 0 keeps files as they are (default 24, for Cloudflare Pages)')
    common.add_argument('--clip-minutes', type=float, default=0, help='keep only the first N minutes of each video')
    common.add_argument('--hide', type=lambda s: [w.strip() for w in s.split(',') if w.strip()], default=[], help='words to remove from titles and notes, comma separated')
    common.add_argument('--fresh', action='store_true', help='remove the sample lessons first')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('fetch', parents=[common])
    f.add_argument('channel', help='channel username, invite link or numeric id')
    f.add_argument('--scan', type=int, default=400, help='how many recent posts to look through')
    f.add_argument('--max-download-mb', type=float, default=400, help='skip videos bigger than this before downloading (default 400)')
    f.set_defaults(run=cmd_fetch)
    i = sub.add_parser('import', parents=[common])
    i.add_argument('folder', help='Telegram Desktop export folder that holds result.json')
    i.set_defaults(run=cmd_import)
    o = p.parse_args(argv)
    o.run(o)


if __name__ == '__main__':
    main()
