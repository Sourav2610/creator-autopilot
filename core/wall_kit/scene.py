"""The evidence wall, built from plan.json (written by core/wall.py): pictures, notes and maps pinned in rows on a
cork board, joined by red string, with one camera travelling from pin to pin on the narrator's words."""
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hindi  # noqa: E402,F401  (patches the engine for Devanagari)
import skia  # noqa: E402
from engine import (HILITE, LOOKS, MUSTARD, RUST, BigText, Counter, Film, GeoMap, PaperDoc, PenMark, Print,  # noqa: E402
                    RegionFill, Route, StringLine, XMarker, text_width)

INK, RED, GREY = (30, 26, 22), (186, 24, 20), (62, 58, 54)
# brighter cork and a softer edge than the engine's default: phones are watched in daylight
LOOK = dict(LOOKS['wall'], board='cork.png', vignette=0.4, grain=0.01, grade=(1.12, 1.09, 1.05))
COLUMNS, STEP_X, STEP_Y = 4, 4700, 7000
WIDE, TALL = 2850, 3350  # the largest print, in world units (a phone screen shows 3840 across at zoom 1)


def ring(x, y, w, h, t):
    """A smooth pen circle (the engine's own one shakes at this size)."""
    mark = PenMark('ellipse', x, y, w, h, t_in=t, dur=0.7, width=34, rgb=RED)
    mark.p = skia.Path()
    for i in range(91):
        a, k = -2.1 + 2 * math.pi * 1.1 * i / 90, 1 + 0.05 * i / 90
        (mark.p.moveTo if i == 0 else mark.p.lineTo)(math.cos(a) * w / 2 * k, math.sin(a) * h / 2 * k)
    return mark


def build_film(doc):
    plan = json.loads((HERE / 'plan.json').read_text(encoding='utf-8'))
    cells, res = plan['cells'], doc.res()
    film = Film(doc.duration, fps=30, look=LOOK)
    add = film.add

    def fit(text, size, room=3300):
        return min(size, size * room / max(1, text_width(res, text, size, 'cond')))

    def words(text, x, y, size, t, back, rgb, **kw):
        add(BigText(text, x, y, fit(text, size), t, bar=back, bar_h=0.98, rgb=rgb, shadow=False, **kw))

    def shot(t, x, y, zoom, rot=0.0, radius=None, strength=0.22):
        # everything sits 160 px higher than centre: the captions need the space below
        film.shot(t, x, y + 570 / zoom, zoom, rot, radius, strength)

    pins = []
    for n, cell in enumerate(cells):
        row, col = divmod(n, COLUMNS)
        x = (col if row % 2 == 0 else COLUMNS - 1 - col) * STEP_X
        y = row * STEP_Y + (300 if col % 2 else -300)
        t = -1.0 if n == 0 else cell['t'] - 0.15
        tilt, bottom, top = (-1.4, 1.2, -0.8, 1.6)[n % 4], y + 900, y - 900
        kind = cell['kind']
        if kind in ('photo', 'ai'):
            meta = doc.meta[cell['id']]
            w = min(WIDE, TALL * meta['w'] / meta['h'])
            h = w * meta['h'] / meta['w']
            top, bottom = y - h / 2, y + h / 2
            add(Print(cell['id'], x, y, w, rot=tilt, t_in=t, label=cell.get('label') or None, label_t=max(0.2, t + 0.5),
                      label_rgb=RED if kind == 'photo' else GREY))
            if cell.get('ring'):
                add(ring(x, y - h * 0.08, w * 0.72, min(h * 0.7, w * 0.8), t + 0.9))
        elif kind == 'count':
            add(Counter(x, y + 300, 1500, cell['value'], t, dur=0.9, caption=cell['label']))
            top, bottom = y - 900, y + 1000
        elif kind == 'paper':
            add(PaperDoc(x, y, 2600, 3000, rot=tilt, t_in=t, rows=11, row_start=0.42, seed=n,
                         header=((cell['heading'], fit(cell['heading'], 420, 2200), 'cond'),
                                 (cell['name'], fit(cell['name'], 300, 2200), 'cond'))))
            add(ring(x, y - 360, 2250, 560, t + 0.9))
            top, bottom = y - 1500, y + 1500
        elif kind == 'map':
            data = doc.map(cell['map'])
            a, b, c, d = data['frame']
            scale = min(3700 / (c - a), 3400 / (d - b))
            sheet = add(GeoMap(data, scale, origin=(x - (a + c) / 2 * scale, y - (b + d) / 2 * scale), t_in=t))
            if data['regions']:
                add(RegionFill(sheet, sorted(data['regions']), RUST, t + 0.3, to_rgb=MUSTARD, t_change=t + 60))
            spots = [sheet.place(p['name']) for p in cell['places']]
            for k, (p, spot) in enumerate(zip(cell['places'], spots)):
                side = 'right' if spot[0] <= x + 100 else 'left'
                add(XMarker(*spot, p['label'], t_in=t + 0.4 + 0.9 * k, side=side, size=2.0, label_size=150))
            if len(spots) == 2:
                add(Route(*spots, t_in=t + 0.6, dur=1.2, bend=0.16, width=36))
            top, bottom = y - (d - b) * scale / 2, y + (d - b) * scale / 2
        if cell.get('note'):
            words(cell['note'], x, top - 300, 480, max(0.0, t + 0.25), HILITE, INK, type_on=0.4)
        if cell.get('tag'):
            words(cell['tag'], x, bottom - 260 if kind in ('photo', 'ai') else bottom + 520, 620,
                  max(0.3, cell['tag_t']), RED, (250, 246, 238), grunge=False, hit=0.6)
        pin = (x, top + 130 if kind != 'count' else top)
        if pins:
            add(StringLine(pins[-1], pin, t_in=max(0.0, t - 0.2), dur=0.7, sag=0.05, width=18, persist=True))
        pins.append(pin)
        end = cells[n + 1]['t'] - 0.25 if n + 1 < len(cells) else plan['speech_end']
        lean = 0.6 if n % 2 else -0.6
        shot(0.0 if n == 0 else cell['t'] + 0.55, x, y, 0.94, lean)
        shot(max(end, cell['t'] + 0.7), x, y + (60 if n % 2 else -60), 1.06, -lean)

    rows = (len(cells) - 1) // COLUMNS + 1
    columns = min(COLUMNS, len(cells))
    mx, my = (columns - 1) * STEP_X / 2, (rows - 1) * STEP_Y / 2
    zoom = min(3840 / (columns * STEP_X + 600), 6000 / (rows * STEP_Y + 800))
    arrive = min(film.duration - 0.6, plan['speech_end'] + 1.3)
    shot(arrive, mx, my, zoom, 0.0, radius=60000, strength=0.02)
    shot(film.duration, mx, my, zoom * 1.04, 0.0, radius=60000, strength=0.02)
    if plan.get('ending'):
        big, line = plan['ending']
        add(BigText(big, mx, my, fit(big, 560 / zoom, 3000 / zoom), arrive - 0.5, bar=RED, bar_h=0.98, rgb=(250, 246, 238),
                    shadow=False, grunge=False, z=90, hit=0.8))
        if line:
            add(BigText(line, mx, my + 480 / zoom, fit(line, 330 / zoom, 3000 / zoom), arrive - 0.2, bar=HILITE, bar_h=0.98,
                        rgb=INK, shadow=False, z=90))
    film.fade_in, film.fade_out = 0.2, 0.5
    return film
