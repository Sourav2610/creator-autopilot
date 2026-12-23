"""Repair or move finished Shorts that already wait on YouTube, from fixes/<name>.json (fix-videos.yml).

Each item: {"job", "video": id on YouTube, "date": new day (19:00 IST), and optionally "media": id of its stored copy,
"cut": seconds to drop at the end, "drop_line": text of a description line that is no longer true}.
With "media" the title is drawn again over a rebuilt background, the new file is uploaded and the old one is withdrawn.
Without it the same video only gets the new publish time.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import cinema, worker_api  # noqa: E402
from tools.load_packs import withdraw  # noqa: E402
from youtube import publish  # noqa: E402

API = 'https://www.googleapis.com/youtube/v3/videos'


def refit(source, output, title, cut=0.0):
    """Keep the 16:9 film in the middle of the Short; rebuild the blurred background and the title around it."""
    source, output = Path(source).resolve(), Path(output).resolve()
    seconds = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(source)],
                                   capture_output=True, text=True, check=True).stdout)
    end = seconds - cut
    (output.parent / 'film_title.ass').write_text(cinema.title_script(title), encoding='utf-8')
    vf = ('crop=1080:606:0:657,split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,'
          'boxblur=30:2,eq=brightness=-0.18[bg];[bg][b]overlay=0:657,ass=film_title.ass[v]')
    if cut:  # hold the last kept picture for a moment, so the closing words are not clipped
        vf = f'trim=end={end:.3f},setpts=PTS-STARTPTS,tpad=stop_mode=clone:stop_duration=0.5,' + vf
        end += 0.5
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(source), '-t', f'{end:.3f}', '-filter_complex', vf, '-map', '[v]',
                    '-map', '0:a', '-af', f'afade=t=out:st={end - 0.4:.3f}:d=0.4', '-c:v', 'libx264', '-preset', 'veryfast',
                    '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(output)],
                   cwd=output.parent, check=True)
    return output


def call(url, token, body=None):
    request = Request(url, data=json.dumps(body).encode() if body else None, method='PUT' if body else 'GET',
                      headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def main():
    items = json.loads((ROOT / 'fixes' / f'{Path(os.environ["FIX"]).name}.json').read_text(encoding='utf-8'))
    token = publish.access_token()
    work = Path('out')
    work.mkdir(exist_ok=True)
    for item in items:
        at = f'{item["date"]}T13:30:00Z'
        old = call(f'{API}?part=snippet,status&id={item["video"]}', token)['items'][0]
        if old['status']['privacyStatus'] == 'public':
            raise SystemExit(f'{item["video"]} is already public; not touched')
        title, video = old['snippet']['title'], item['video']
        if item.get('media'):
            source = work / f'{item["job"]}-old.mp4'
            request = Request(f'{os.environ["WORKER_URL"].rstrip("/")}/media/{item["media"]}', headers={'User-Agent': 'creator-autopilot/1.0'})
            with urlopen(request, timeout=120) as response:
                source.write_bytes(response.read())
            fixed = refit(source, work / f'{item["job"]}.mp4', title, item.get('cut', 0))
            lines = [line for line in old['snippet']['description'].split('\n')
                     if not (item.get('drop_line') and item['drop_line'] in line)]
            video = publish.upload(fixed, {'title': title, 'description': '\n'.join(lines),
                                           'tags': old['snippet'].get('tags', [])}, token, at)
            publish.add_to_playlist(video, 'Kahani Ka Saboot | Shorts', token)
            print(f'{item["job"]}: old copy {withdraw(item["video"], token)}')
        else:
            call(f'{API}?part=status', token, {'id': video, 'status': {
                'privacyStatus': 'private', 'publishAt': at, 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}})
        url = f'https://youtube.com/shorts/{video}'
        worker_api.memory_put(f'pack:{item["job"]}', {'note': 'video already on YouTube'}, days=30)
        worker_api.report(item['job'], 'scheduled', url, url=url, video_id=video, title=title, platform='youtube', kind='short',
                          date=item['date'], time='19:00', publish_at=f'{item["date"]}T13:30:00.000Z', source='schedule',
                          attempt=1, approved=True, publishing=True)
        print(f'{item["job"]}: {url} scheduled for {at}')


if __name__ == '__main__':
    main()
