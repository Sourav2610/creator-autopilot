"""Test: the three film motion graphics through core/graphics.py, joined with one ordinary film shot by the same
stream-copy concat the film uses. Writes graphics-test/graphics.mp4. Run by .github/workflows/hyperframes-test.yml."""
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import cinema, graphics, media  # noqa: E402

work = Path('graphics-test')
work.mkdir(exist_ok=True)
items = [({'kind': 'chapter', 'label': 'अध्याय 1', 'title': 'पत्थर का रथ', 'sub': 'ओडिशा के समुद्र तट पर एक मंदिर, जो रथ की तरह बना है…'}, 3.2),
         ({'kind': 'number', 'value': 24, 'label': 'पत्थर के पहिए'}, 3.4),
         ({'kind': 'timeline', 'heading': 'समयरेखा', 'points': [{'year': '1250', 'event': 'मंदिर बना'},
           {'year': '1837', 'event': 'मुख्य शिखर गिरा'}, {'year': '1903', 'event': 'मंडप में रेत भरी गई'},
           {'year': '1984', 'event': 'यूनेस्को धरोहर'}]}, 5.8)]
shots = []
for index, (data, seconds) in enumerate(items):
    started = time.time()
    out = graphics.render(work, index, data, seconds)
    print(data['kind'], 'ok' if out else 'FAILED', round(time.time() - started, 1), 's')
    if not out:
        sys.exit(1)
    shots.append(out)
plain = np.full((1080, 1920, 3), 60, np.uint8)
shots.append(cinema.shot(work, 9, plain, 2.0, False, 'none', 'wide', 'drift', 'dip',
                         depth=np.full((1080, 1920), 0.5, np.float32), seed=1, film=True))
(work / 'list.txt').write_text(''.join(f"file '{s.name}'\n" for s in shots), encoding='utf-8')
media.run('-f', 'concat', '-safe', 0, '-i', 'list.txt', '-c:v', 'copy', 'graphics.mp4', cwd=work)
media.run('-xerror', '-v', 'error', '-i', work / 'graphics.mp4', '-f', 'null', '-')
print('joined', round(media.duration(work / 'graphics.mp4'), 2), 's (expected', sum(s for _, s in items) + 2.0, ')')
subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height,r_frame_rate', '-of', 'compact',
                str(work / 'graphics.mp4')])
