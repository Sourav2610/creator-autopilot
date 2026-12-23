"""Hindi captions for the sample: short phrases timed by their share of each spoken line, as an ASS file."""
import json
import pathlib
import re
import sys

project = pathlib.Path(sys.argv[1])


def stamp(t):
    return f'{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}'


def phrases(text, most=5):
    """Break at punctuation first, then into even groups of at most `most` words."""
    for part in re.split(r'(?<=[,।])\s*', text):
        words = part.split()
        groups = -(-len(words) // most)
        for i in range(groups):
            yield ' '.join(words[round(i * len(words) / groups):round((i + 1) * len(words) / groups)])


out = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920', '', '[V4+ Styles]',
       'Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV',
       'Style: C,Mukta,66,&H00FFFFFF,&H00101010,&H80000000,-1,1,5,2,2,70,70,360', '', '[Events]',
       'Format: Layer, Start, End, Style, Text']
for seg in json.loads((project / 'audio' / 'timing.json').read_text())['segments']:
    parts = list(phrases(seg['vo']))
    total, t = sum(len(p) for p in parts), seg['start']
    for part in parts:
        end = t + seg['duration'] * len(part) / total
        out.append(f"Dialogue: 0,{stamp(t)},{stamp(end)},C,{part.rstrip(',।')}")
        t = end
(project / 'captions.ass').write_text('\n'.join(out) + '\n', encoding='utf-8')
