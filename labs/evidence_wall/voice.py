"""Our narrator reads each line; writes the clips and the segment list the film engine is timed on."""
import json
import pathlib
import sys

from core import media

project = pathlib.Path(sys.argv[1])
lines = json.loads((project / 'script.json').read_text(encoding='utf-8'))['lines']
(project / 'audio' / 'lines').mkdir(parents=True, exist_ok=True)
for line in lines:
    media.write_wav(media.speak(line['text'], 1.08), project / 'audio' / 'lines' / f"seg{line['id']:02d}.wav")
(project / 'audio' / 'segments.json').write_text(json.dumps({'segments': [
    {'id': l['id'], 'scene': 'short', 'caption': l['text'], 'vo': l['text'], 'gap_after': l.get('gap_after', 0.22)} for l in lines]}))
media.write_wav(media.drone(90), project / 'audio' / 'music.wav')
