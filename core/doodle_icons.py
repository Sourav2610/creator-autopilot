"""Hand-drawn pictures that come alive under a shayari line in the text-doodle reel.

Each picture matches a word of the line (a lamp's flame flickers for "दिया", steam rises from a cup for "चाय").
draw() is called for every frame: the still lines are drawn in first like a pen sketch (reveal 0..1), then the
living part (flame, steam, rain, beating heart...) moves with `age`, the seconds since the picture appeared.
"""
import math

import numpy as np
from PIL import Image, ImageDraw

KINDS = ['diya', 'candle', 'chai', 'handkerchief', 'letter', 'book', 'rain', 'tear', 'rose', 'bird', 'waves', 'stars', 'sun',
         'clock', 'road', 'leaf', 'house', 'broken_heart', 'moon', 'eye', 'heart']
# Words that call for each picture, most specific first (the first kind in KINDS order with a match wins).
WORDS = {
    # Only words that always mean a lamp: दिया/दिए also mean "gave" (रुमाल दिया), so they are left to the AI reader.
    'diya': ['दीया', 'दीपक', 'दीप', 'चराग़', 'चराग', 'चिराग़', 'चिराग', 'लौ'],
    'handkerchief': ['रुमाल', 'रूमाल'],
    'candle': ['शमा', 'शम्अ', 'मोमबत्ती', 'परवाना', 'परवाने'],
    'chai': ['चाय', 'चुस्की', 'प्याला', 'प्याली', 'कॉफ़ी', 'कॉफी'],
    'letter': ['ख़त', 'खत', 'चिट्ठी', 'पैग़ाम', 'पैगाम', 'संदेसा'],
    'book': ['किताब', 'पन्ने', 'पन्ना', 'वरक़', 'काग़ज़', 'कागज़', 'कागज', 'डायरी'],
    'rain': ['बारिश', 'बरसात', 'बादल', 'सावन', 'बूँद', 'बूंद', 'बरसे', 'बरसा'],
    'tear': ['आँसू', 'आंसू', 'अश्क', 'रोया', 'रोते', 'रोना', 'भीग', 'नम'],
    'rose': ['गुलाब', 'फूल', 'गुल', 'बहार', 'ख़ुशबू', 'खुशबू'],
    'bird': ['परिंदा', 'परिंदे', 'पंछी', 'उड़ान', 'उड़'],
    'waves': ['समंदर', 'समुंदर', 'दरिया', 'लहर', 'सागर', 'नदी', 'साहिल', 'किनारा', 'किनारे'],
    'stars': ['तारे', 'तारा', 'सितारे', 'सितारा', 'सितारों', 'तारों'],
    'sun': ['सूरज', 'सुबह', 'धूप', 'सहर', 'उजाला'],
    'clock': ['वक़्त', 'वक्त', 'लम्हा', 'लम्हे', 'घड़ी', 'बरसों', 'उम्र', 'ज़माना', 'ज़माने', 'इंतज़ार', 'इंतजार'],
    'road': ['रास्ता', 'रास्ते', 'राह', 'सफ़र', 'सफर', 'मंज़िल', 'मंजिल', 'क़दम', 'कदम', 'गली'],
    'leaf': ['पत्ते', 'पत्ता', 'हवा', 'पतझड़', 'ख़िज़ाँ', 'शाख़', 'शाख'],
    'house': ['घर', 'आँगन', 'आंगन', 'मकान', 'छत', 'दरवाज़ा', 'दरवाजा'],
    'broken_heart': ['टूटा', 'टूटे', 'टूट', 'बिखर', 'दर्द', 'ज़ख़्म', 'ज़ख्म', 'जुदा', 'बिछड़'],
    'moon': ['चाँद', 'चांद', 'रात', 'शाम', 'महताब', 'माहताब', 'क़मर', 'चाँदनी', 'चांदनी'],
    'eye': ['आँख', 'आंख', 'नज़र', 'नजर', 'निगाह', 'नज़रें', 'नजरें'],
    'heart': ['दिल', 'इश्क़', 'इश्क', 'मोहब्बत', 'मुहब्बत', 'प्यार', 'चाहत'],
}
MOOD_DEFAULT = {'sad': ['moon', 'tear', 'leaf', 'rain'], 'romantic': ['heart', 'rose', 'stars', 'chai'],
                'hopeful': ['sun', 'bird', 'road', 'stars'], 'spiritual': ['diya', 'sun', 'stars', 'candle']}

FLAME_OUT, FLAME_IN = (244, 132, 28), (255, 214, 92)
TEA, WATER, LEAF, GOLD, ROSE = (139, 84, 46), (66, 128, 200), (86, 146, 66), (232, 178, 52), (205, 40, 60)


def pick(lines, hints=None, mood='sad'):
    """One picture per line: a word in the line first, then the writer's hint, then the mood's own set."""
    chosen = []
    pool = MOOD_DEFAULT.get(str(mood).lower(), MOOD_DEFAULT['sad'])
    for n, line in enumerate(lines):
        words = str(line).replace(',', ' ').replace('।', ' ').split()
        kind = next((k for k in KINDS if any(w.startswith(key) for w in words for key in WORDS[k])), None)
        hint = str(hints[n]).strip().lower() if hints and n < len(hints) and hints[n] else None
        if hint == 'none':  # the reader found nothing to draw for this line: better nothing than a wrong picture
            chosen.append(None)
            continue
        if hint in KINDS:  # the AI read the whole line and knows what it means: it wins over a single word
            kind = hint
        if not kind:
            kind = next((k for k in pool if not chosen or chosen[-1] != k), pool[0])
            pool = pool[1:] + pool[:1]
        chosen.append(kind)
    return chosen


def key_word(line, kind):
    """Index of the word worth a pen mark: the one the picture is about, else the weightiest word."""
    words = str(line).split()
    small = {'है', 'हैं', 'था', 'थे', 'थी', 'ने', 'को', 'की', 'के', 'का', 'में', 'से', 'पर', 'और', 'भी', 'तो', 'ही',
             'जो', 'वो', 'ये', 'हम', 'तुम', 'मैं', 'मुझे', 'किसी', 'कोई', 'अब', 'जब', 'तब', 'क्या', 'कि', 'ना', 'न', 'नहीं'}
    for n, w in enumerate(words):
        if kind and any(w.startswith(k) for k in WORDS.get(kind, [])):
            return n
    scored = [(len(w.strip(',.।!?')), n) for n, w in enumerate(words) if w.strip(',.।!?') not in small]
    return max(scored)[1] if scored else len(words) - 1


# ---------------- geometry helpers (unit coordinates, about -1..1) ----------------
def _ell(cx, cy, rx, ry, a0=0.0, a1=2 * math.pi, n=60):
    a = np.linspace(a0, a1, n)
    return np.stack([cx + rx * np.cos(a), cy + ry * np.sin(a)], 1)


def _seg(*points, n=14):
    out = [np.linspace(points[i], points[i + 1], n) for i in range(len(points) - 1)]
    return np.concatenate(out)


def _heart(cx, cy, r, n=80):
    a = np.linspace(0, 2 * math.pi, n)
    x = 16 * np.sin(a) ** 3
    y = -(13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a))
    return np.stack([cx + x * r / 16, cy + y * r / 16], 1)


def _star(cx, cy, r, n=5):
    pts = []
    for k in range(2 * n + 1):
        a = -math.pi / 2 + k * math.pi / n
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return np.array(pts)


def _flame(cx, cy, h, age, seed=0):
    """A flickering flame standing on (cx, cy), `h` tall: outer and inner outline."""
    flick = 1 + 0.10 * math.sin(age * 13 + seed) + 0.06 * math.sin(age * 7.3 + 2 * seed)
    sway = 0.10 * math.sin(age * 5.1 + seed) + 0.04 * math.sin(age * 11.7)
    v = np.linspace(0, 1, 30)
    width = 0.42 * h * np.sqrt(np.sin(np.pi * np.clip(v * 0.82 + 0.18, 0, 1))) * (1 - v) ** 0.55
    y = cy - h * flick * v
    x_mid = cx + sway * h * v ** 2
    left = np.stack([x_mid - width, y], 1)
    right = np.stack([x_mid + width, y], 1)[::-1]
    outer = np.concatenate([left, right])
    inner = np.stack([cx + (outer[:, 0] - cx) * 0.5, cy + (outer[:, 1] - cy) * 0.55], 1)
    return outer, inner, flick


# ---------------- the pictures ----------------
def _parts(kind, age, ink, accent):
    """(still strokes, living shapes) for a picture at `age` seconds. A stroke is (points, colour, width);
    a living shape is (kind, points, colour, width or None for filled, alpha)."""
    still, live = [], []
    if kind == 'diya':
        still += [(_ell(0, 0.25, 0.9, 0.42, 0, math.pi), ink, 1), (_ell(0, 0.25, 0.9, 0.14), ink, 1),
                  (_seg((0.86, 0.2), (1.18, 0.02), (0.78, 0.12)), ink, 1), (_ell(0, 0.72, 0.34, 0.08), ink, 1),
                  (_seg((-0.5, 0.45), (-0.3, 0.52), (-0.1, 0.45), (0.1, 0.52), (0.3, 0.45), (0.5, 0.52)), accent, 0.7)]
        outer, inner, flick = _flame(1.08, 0.04, 0.62, age)
        live += [('ellipse', (1.08, -0.22, 0.42 * flick, 0.5 * flick), FLAME_IN, None, 55),
                 ('poly', outer, FLAME_OUT, None, 255), ('poly', inner, FLAME_IN, None, 255)]
    elif kind == 'candle':
        still += [(_seg((-0.25, -0.1), (-0.25, 0.85), (0.25, 0.85), (0.25, -0.1)), ink, 1),
                  (_ell(0, -0.1, 0.25, 0.07), ink, 1), (_seg((0, -0.12), (0, -0.24)), ink, 0.8),
                  (_seg((0.1, -0.05), (0.13, 0.2), (0.16, 0.25)), accent, 0.7), (_ell(0, 0.9, 0.55, 0.1), ink, 1)]
        outer, inner, flick = _flame(0, -0.22, 0.6, age, 1)
        live += [('ellipse', (0, -0.48, 0.45 * flick, 0.55 * flick), FLAME_IN, None, 50),
                 ('poly', outer, FLAME_OUT, None, 255), ('poly', inner, FLAME_IN, None, 255)]
    elif kind == 'chai':
        body = _seg((-0.6, -0.15), (-0.55, 0.25), (-0.42, 0.55), (0.42, 0.55), (0.55, 0.25), (0.6, -0.15), n=12)
        still += [(body, ink, 1), (_ell(0, -0.15, 0.6, 0.12), ink, 1),
                  (_ell(0.74, 0.17, 0.2, 0.2, -1.9, 1.9), ink, 1), (_ell(0, 0.63, 0.95, 0.13), ink, 1),
                  (_seg((-0.3, 0.2), (0.3, 0.2)), accent, 0.7)]
        live.append(('poly', _ell(0, -0.14, 0.52, 0.08), TEA, None, 255))
        for k, x0 in enumerate((-0.25, 0.02, 0.28)):  # steam curls rising and fading
            v = np.linspace(0, 1, 40)
            x = x0 + 0.09 * np.sin(7 * v - 3.2 * age + k * 2.1) * (0.4 + v)
            y = -0.32 - 1.05 * v
            live.append(('steam', np.stack([x, y], 1), (118, 112, 108), 1.1, 235))
    elif kind == 'moon':
        a = np.linspace(0.3 * math.pi, 1.7 * math.pi, 50)
        outer = np.stack([0.75 * np.cos(a), 0.75 * np.sin(a)], 1)
        inner = np.stack([0.32 + 0.58 * np.cos(a[::-1]), 0.52 * np.sin(a[::-1])], 1)
        crescent = np.concatenate([outer, inner])
        live.append(('poly', crescent, GOLD, None, 120))
        still.append((crescent, ink, 1))
        for k, (x, y, r) in enumerate([(0.75, -0.65, 0.16), (1.0, 0.1, 0.1), (0.62, 0.7, 0.12)]):
            twinkle = 0.6 + 0.4 * abs(math.sin(age * 2.4 + k * 1.7))
            live.append(('poly', _star(x, y, r * twinkle), GOLD, None, 255))
    elif kind == 'rain':
        for cx, cy, r in [(-0.45, -0.35, 0.38), (0.05, -0.55, 0.5), (0.5, -0.33, 0.38)]:
            still.append((_ell(cx, cy, r, r * 0.85, math.pi * 0.9, math.pi * 2.1), ink, 1))
        still.append((_seg((-0.83, -0.2), (0.88, -0.2)), ink, 1))
        for k in range(9):
            x = -0.7 + k * 0.18
            fall = ((age * 1.4 + k * 0.37) % 1.0)
            y = -0.1 + fall * 1.1
            live.append(('line', np.array([(x - 0.03, y), (x - 0.07, y + 0.16)]), WATER, 0.8, int(255 * (1 - fall))))
    elif kind in ('heart', 'broken_heart'):
        beat = 1 + 0.09 * max(0.0, math.sin(age * 2 * math.pi * 1.1)) ** 4 if kind == 'heart' else 1.0
        if kind == 'heart':
            shape = _heart(0, 0, 0.8 * beat)
            live += [('poly', shape, ROSE, None, 210), ('line', shape, ink, 1, 255)]
        else:
            part = min(1.0, age / 2.0) * 0.12
            crack = [(0.0, -0.45), (-0.12, -0.2), (0.1, 0.0), (-0.08, 0.25), (0.02, 0.62)]
            whole = _heart(0, 0, 0.8)
            left = np.array([p for p in whole if p[0] <= 0] + crack[::-1])
            right = np.array([p for p in whole if p[0] >= 0] + crack)
            for half, dx, rot in ((left, -part, -part), (right, part, part)):
                c, s_ = math.cos(rot * 0.6), math.sin(rot * 0.6)
                moved = np.stack([half[:, 0] * c - half[:, 1] * s_ + dx, half[:, 0] * s_ + half[:, 1] * c], 1)
                live += [('poly', moved, ROSE, None, 200), ('line', moved, ink, 1, 255)]
    elif kind == 'tear':
        top = _ell(0, 0.25, 0.95, 0.75, math.pi * 1.18, math.pi * 1.82)
        low = _ell(0, -0.55, 0.95, 0.75, math.pi * 0.18, math.pi * 0.82)
        still += [(top, ink, 1), (low, ink, 1), (_ell(0, -0.15, 0.27, 0.27), ink, 1)]
        live.append(('poly', _ell(0, -0.15, 0.12, 0.12), ink, None, 255))
        fall = (age * 0.55) % 1.0
        ty = 0.05 + fall * 0.9
        drop = np.concatenate([[(0.32, ty - 0.18)], _ell(0.32, ty, 0.08, 0.09, -0.3, math.pi + 0.3, 20)])
        live += [('poly', drop, WATER, None, int(255 * min(1, (1 - fall) * 2))),
                 ('line', np.vstack([drop, drop[:1]]), ink, 0.6, int(255 * min(1, (1 - fall) * 2)))]
    elif kind == 'rose':
        sway = 0.08 * math.sin(age * 1.6)
        a = np.linspace(0, 4.5 * math.pi, 80)
        spiral = np.stack([0.06 * a * np.cos(a) + sway, -0.45 + 0.05 * a * np.sin(a)], 1)
        petals = _ell(sway, -0.42, 0.5, 0.42, 0, 2 * math.pi)
        live += [('poly', petals, ROSE, None, 200), ('line', petals, ink, 1, 255), ('line', spiral, ink, 0.8, 255)]
        still += [(_seg((0, 0.0), (0.04, 0.45), (0, 0.95)), LEAF, 1),
                  (_ell(0.25, 0.45, 0.24, 0.1, 0, 2 * math.pi), LEAF, 0.9), (_ell(-0.22, 0.65, 0.2, 0.08), LEAF, 0.9)]
    elif kind == 'clock':
        still += [(_ell(0, 0, 0.85, 0.85), ink, 1), (_ell(0, 0, 0.92, 0.92, 0, 2 * math.pi), accent, 0.6)]
        for k in range(12):
            a = k * math.pi / 6
            still.append((_seg((0.72 * math.cos(a), 0.72 * math.sin(a)), (0.82 * math.cos(a), 0.82 * math.sin(a)), n=3), ink, 0.8))
        minute, hour = age * 1.2 - math.pi / 2, age * 0.1 - math.pi / 3
        live += [('line', np.array([(0, 0), (0.65 * math.cos(minute), 0.65 * math.sin(minute))]), ink, 1, 255),
                 ('line', np.array([(0, 0), (0.42 * math.cos(hour), 0.42 * math.sin(hour))]), accent, 1.2, 255)]
    elif kind == 'book':
        still += [(_seg((0, -0.45), (-0.9, -0.55), (-0.9, 0.5), (0, 0.6), (0.9, 0.5), (0.9, -0.55), (0, -0.45), (0, 0.6)), ink, 1)]
        for k in range(4):
            y = -0.3 + k * 0.2
            still += [(_seg((-0.75, y - 0.02), (-0.12, y + 0.04), n=6), accent, 0.5),
                      (_seg((0.12, y + 0.04), (0.75, y - 0.02), n=6), accent, 0.5)]
        turn = (age * 0.45) % 1.0  # a page turning over, again and again
        x = 0.9 * math.cos(math.pi * turn)
        lift = 0.18 * math.sin(math.pi * turn)
        page = np.array([(0, -0.45), (x, -0.55 - lift), (x, 0.5 - lift), (0, 0.6)])
        live += [('poly', page, (250, 246, 236), None, 235), ('line', np.vstack([page, page[:1]]), ink, 0.8, 255)]
    elif kind == 'letter':
        bob = 0.06 * math.sin(age * 2.2)
        box = np.array([(-0.85, -0.45), (0.85, -0.45), (0.85, 0.5), (-0.85, 0.5), (-0.85, -0.45)]) + (0, bob)
        flap = _seg((-0.85, -0.45 + bob), (0, 0.1 + bob), (0.85, -0.45 + bob))
        live += [('poly', box, (250, 244, 230), None, 255), ('line', box, ink, 1, 255), ('line', flap, ink, 1, 255),
                 ('poly', _heart(0, 0.12 + bob, 0.16), ROSE, None, 255)]
    elif kind == 'bird':
        for k, (x0, y0, size) in enumerate([(-0.3, 0.0, 1.0), (0.45, -0.35, 0.6)]):
            flap = math.sin(age * 6 + k * 1.3)
            x = x0 + 0.1 * math.sin(age * 0.8 + k)
            wing = 0.35 * flap
            pts = np.array([(x - 0.5 * size, y0 - (0.1 + wing) * size), (x - 0.18 * size, y0 - 0.12 * size * flap),
                            (x, y0), (x + 0.18 * size, y0 - 0.12 * size * flap), (x + 0.5 * size, y0 - (0.1 + wing) * size)])
            live.append(('curve', pts, ink, 1.1, 255))
    elif kind == 'sun':
        live.append(('poly', _ell(0, 0, 0.42, 0.42), GOLD, None, 220))
        still.append((_ell(0, 0, 0.42, 0.42), ink, 1))
        for k in range(12):
            a = k * math.pi / 6 + age * 0.35
            r1 = 0.58 + 0.08 * math.sin(age * 3 + k)
            live.append(('line', np.array([(0.55 * math.cos(a), 0.55 * math.sin(a)), (r1 * 1.4 * math.cos(a), r1 * 1.4 * math.sin(a))]),
                         GOLD if k % 2 else accent, 0.9, 255))
    elif kind == 'waves':
        for k in range(3):
            x = np.linspace(-1, 1, 60)
            y = -0.35 + k * 0.38 + 0.09 * np.sin(5 * x + age * 2.2 + k * 1.1)
            live.append(('line', np.stack([x, y], 1), WATER if k != 1 else ink, 1, 255))
        still.append((_seg((-0.2, -0.75), (0.05, -0.95), (0.3, -0.75), n=8), ink, 0.8))
    elif kind == 'stars':
        for k, (x, y, r) in enumerate([(0, -0.1, 0.38), (-0.7, -0.6, 0.18), (0.7, -0.5, 0.22), (-0.6, 0.55, 0.15),
                                       (0.65, 0.5, 0.2)]):
            twinkle = 0.65 + 0.35 * abs(math.sin(age * 2.0 + k * 1.3))
            shape = _star(x, y, r * twinkle)
            live += [('poly', shape, GOLD, None, 230), ('line', shape, ink, 0.6, 255)]
    elif kind == 'eye':
        blink = (age % 3.2)
        lid = 1.0 if blink > 0.25 else abs(blink - 0.125) / 0.125
        top = _ell(0, 0.25 + 0.5 * (1 - lid), 0.95, 0.75 * lid + 0.05, math.pi * 1.18, math.pi * 1.82)
        low = _ell(0, -0.55, 0.95, 0.75, math.pi * 0.18, math.pi * 0.82)
        live += [('line', top, ink, 1, 255), ('line', low, ink, 1, 255)]
        if lid > 0.5:
            live += [('line', _ell(0, -0.15, 0.27 * lid, 0.27 * lid), ink, 1, 255),
                     ('poly', _ell(0, -0.15, 0.12 * lid, 0.12 * lid), ink, None, 255)]
        for k in range(5):
            a = math.pi * (1.25 + k * 0.125)
            still.append((_seg((0.95 * math.cos(a) * 0.95, -0.3 + 0.78 * math.sin(a)),
                               (1.1 * math.cos(a), -0.32 + 0.95 * math.sin(a)), n=3), ink, 0.6))
    elif kind == 'road':
        still += [(_seg((-0.95, 0.9), (-0.06, -0.6)), ink, 1), (_seg((0.95, 0.9), (0.06, -0.6)), ink, 1),
                  (_seg((-1.0, -0.6), (1.0, -0.6)), accent, 0.6)]
        for k in range(5):
            v = ((age * 0.5 + k / 5) % 1.0)
            y0, y1 = -0.6 + 1.5 * v ** 1.6, -0.6 + 1.5 * min(1, v + 0.07) ** 1.6
            live.append(('line', np.array([(0, y0), (0, y1)]), accent, 0.4 + 1.2 * v, 255))
    elif kind == 'leaf':
        still.append((_seg((-0.9, -0.85), (-0.3, -0.7), (0.4, -0.85), (0.95, -0.75), n=10), ink, 1))
        for k in range(3):
            fall = (age * 0.3 + k / 3) % 1.0
            x = -0.5 + k * 0.5 + 0.25 * math.sin(age * 2 + k * 2)
            y = -0.6 + fall * 1.45
            rot = math.sin(age * 2.3 + k) * 0.9
            leaf = _ell(0, 0, 0.17, 0.08)
            c, s_ = math.cos(rot), math.sin(rot)
            leaf = np.stack([x + leaf[:, 0] * c - leaf[:, 1] * s_, y + leaf[:, 0] * s_ + leaf[:, 1] * c], 1)
            alpha = int(255 * min(1, (1 - fall) * 3))
            live += [('poly', leaf, LEAF if k != 1 else GOLD, None, alpha), ('line', leaf, ink, 0.5, alpha)]
    elif kind == 'handkerchief':
        wave = 0.06 * math.sin(age * 2.4)
        cloth = np.array([(-0.7, -0.55 + wave), (0.65, -0.62 - wave), (0.75, 0.55 + wave), (-0.6, 0.62 - wave)])
        fold = _seg((-0.7, -0.55 + wave), (0.75, 0.55 + wave), n=10)
        live += [('poly', cloth, (246, 240, 228), None, 255), ('line', np.vstack([cloth, cloth[:1]]), ink, 1, 255),
                 ('line', fold, ink, 0.5, 200)]
        for k in range(10):  # embroidered border in the accent colour
            a = k / 10
            live.append(('line', np.array([(-0.55 + 1.2 * a, -0.48 - 0.07 * a + wave * (1 - 2 * a)),
                                           (-0.5 + 1.2 * a, -0.5 - 0.07 * a + wave * (1 - 2 * a))]), accent, 0.7, 255))
        live.append(('poly', _heart(0.42, 0.3, 0.14), ROSE, None, 255))
    else:  # house
        still += [(_seg((-0.7, 0.85), (-0.7, -0.05), (0, -0.65), (0.7, -0.05), (0.7, 0.85), (-0.7, 0.85)), ink, 1),
                  (_seg((-0.15, 0.85), (-0.15, 0.4), (0.15, 0.4), (0.15, 0.85)), ink, 1),
                  (_seg((0.3, 0.1), (0.55, 0.1), (0.55, 0.35), (0.3, 0.35), (0.3, 0.1)), accent, 0.8),
                  (_seg((0.35, -0.35), (0.35, -0.62), (0.52, -0.62), (0.52, -0.2)), ink, 1)]
        live.append(('poly', np.array([(0.3, 0.1), (0.55, 0.1), (0.55, 0.35), (0.3, 0.35)]), FLAME_IN, None, 150))
        v = np.linspace(0, 1, 40)
        smoke = np.stack([0.44 + 0.1 * np.sin(6 * v - 3 * age) * (0.3 + v), -0.66 - 0.6 * v], 1)
        live.append(('steam', smoke, (150, 150, 150), 0.9, 200))
    return still, live


def _px(points, cx, cy, s):
    return [(cx + float(x) * s, cy + float(y) * s) for x, y in points]


def draw(frame, kind, center, size, age, reveal, fade, palette, wobble=None):
    """Draw picture `kind` onto RGB `frame` around `center`, `size` pixels per unit."""
    ink, accent = palette['ink'], palette['accent']
    still, live = _parts(kind, age, ink, accent)
    span = int(size * 2.8)
    layer = Image.new('RGBA', (span * 2, span * 2), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    cx = cy = span
    width = max(3, int(size * 0.05))
    lengths = [float(np.sum(np.linalg.norm(np.diff(p, axis=0), axis=1))) for p, _, _ in still] or [1.0]
    budget = sum(lengths) * min(1.0, reveal / 0.75)
    for (points, colour, weight), length in zip(still, lengths):
        if budget <= 0:
            break
        share = min(1.0, budget / max(length, 1e-6))
        budget -= length
        points = wobble(points) if wobble and len(points) >= 6 else points
        count = max(2, int(len(points) * share))
        pen.line(_px(points[:count], cx, cy, size), fill=colour + (255,), width=max(2, int(width * weight)),
                 joint='curve')
    life = max(0.0, min(1.0, (reveal - 0.45) / 0.55))  # the living part fades in as the sketch completes
    if life > 0:
        glow = Image.new('RGBA', layer.size, (0, 0, 0, 0))
        glow_pen = ImageDraw.Draw(glow)
        for shape, points, colour, weight, alpha in live:
            a = int(alpha * life)
            if shape == 'ellipse':
                x, y, rx, ry = points
                glow_pen.ellipse([cx + (x - rx) * size, cy + (y - ry) * size, cx + (x + rx) * size, cy + (y + ry) * size],
                                 fill=colour + (a,))
            elif shape == 'poly':
                pen.polygon(_px(points, cx, cy, size), fill=colour + (a,))
            elif shape == 'steam':
                pts = _px(points, cx, cy, size)
                for k in range(len(pts) - 1):  # thickest and darkest at the cup, gone at the top
                    v = k / (len(pts) - 1)
                    pen.line([pts[k], pts[k + 1]], fill=colour + (int(a * math.sin(math.pi * min(1, v * 1.15))),),
                             width=max(2, int(width * weight * (1 - 0.5 * v))))
            elif shape == 'curve':
                pen.line(_px(points, cx, cy, size), fill=colour + (a,), width=max(2, int(width * weight)), joint='curve')
            else:
                pen.line(_px(points, cx, cy, size), fill=colour + (a,), width=max(2, int(width * weight)), joint='curve')
        layer = Image.alpha_composite(glow, layer)
    if fade < 1:
        layer.putalpha(layer.getchannel('A').point(lambda v: int(v * fade)))
    frame.paste(layer, (int(center[0] - span), int(center[1] - span)), layer)


# ---------------- two friends (a reel where a friend also speaks) ----------------
FRIENDS = [  # the owner (left) and his friend (right): shirt, hair, cap
    {'shirt': (178, 38, 30), 'hair': (30, 26, 24), 'cap': None, 'skin': (226, 184, 150)},
    {'shirt': (52, 96, 160), 'hair': (40, 30, 24), 'cap': (230, 170, 40), 'skin': (210, 165, 128)},
]


def draw_friend(frame, who, center, size, age, talk, listening, palette):
    """One cartoon friend: round head, hair, blinking eyes, a mouth that opens with his voice (`talk` 0..1),
    a small bounce while he speaks, a turn of the head towards the other while he listens."""
    look = FRIENDS[who]
    ink = palette['ink']
    span = int(size * 2.6)
    layer = Image.new('RGBA', (span * 2, span * 2), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    cx, cy = span, span
    bounce = (0.05 * talk + 0.015 * math.sin(age * 2.2 + who)) * size
    turn = (0.12 if who == 0 else -0.12) * size if listening else 0.0
    px = lambda x, y: (cx + x * size, cy + y * size - bounce)
    width = max(3, int(size * 0.05))
    # body: shoulders and shirt
    body = [px(-0.75, 1.75), px(-0.62, 0.95), px(-0.3, 0.72), px(0.3, 0.72), px(0.62, 0.95), px(0.75, 1.75)]
    pen.polygon(body, fill=look['shirt'] + (255,), outline=ink + (255,), width=width)
    pen.line([px(-0.12, 0.72), px(0, 0.9), px(0.12, 0.72)], fill=ink + (255,), width=max(2, width - 1))
    # arm: the speaker's hand moves while he talks
    swing = math.sin(age * 5.5) * 0.18 * talk
    hand = (0.58 if who == 0 else -0.58) + swing, 0.95 - 0.25 * talk
    pen.line([px((0.55 if who == 0 else -0.55), 1.05), px(*hand)], fill=look['shirt'] + (255,), width=int(size * 0.16))
    pen.ellipse([px(hand[0] - 0.09, hand[1] - 0.09), px(hand[0] + 0.09, hand[1] + 0.09)], fill=look['skin'] + (255,),
                outline=ink + (255,), width=max(2, width - 1))
    # neck and head
    hx = turn / size
    pen.rectangle([px(-0.12, 0.45), px(0.12, 0.75)], fill=look['skin'] + (255,))
    pen.ellipse([px(hx - 0.5, -0.55), px(hx + 0.5, 0.55)], fill=look['skin'] + (255,), outline=ink + (255,), width=width)
    # hair (or cap)
    if look['cap']:
        pen.chord([px(hx - 0.52, -0.62), px(hx + 0.52, 0.3)], 180, 360, fill=look['cap'] + (255,), outline=ink + (255,),
                  width=width)
        visor = (0.35 if who == 0 else -0.75) + hx
        pen.rectangle([px(visor, -0.2), px(visor + 0.4, -0.12)], fill=look['cap'] + (255,), outline=ink + (255,))
    else:
        pen.chord([px(hx - 0.53, -0.6), px(hx + 0.53, 0.25)], 185, 355, fill=look['hair'] + (255,))
    # eyes: blink every few seconds, look at the other friend while listening
    blink = (age + who * 1.3) % 3.7 < 0.12
    gaze = (0.06 if who == 0 else -0.06) if listening else 0.0
    for ex in (-0.19, 0.19):
        x, y = hx + ex + gaze, -0.02
        if blink:
            pen.line([px(x - 0.07, y), px(x + 0.07, y)], fill=ink + (255,), width=width)
        else:
            pen.ellipse([px(x - 0.055, y - 0.075), px(x + 0.055, y + 0.075)], fill=ink + (255,))
    # mouth: a line at rest, an open oval while speaking
    open_ = 0.03 + 0.16 * talk * (0.6 + 0.4 * abs(math.sin(age * 17)))
    if talk > 0.05:
        pen.ellipse([px(hx - 0.13, 0.27 - open_ / 2), px(hx + 0.13, 0.27 + open_ / 2)], fill=(90, 30, 30, 255),
                    outline=ink + (255,), width=max(2, width - 1))
    else:
        pen.arc([px(hx - 0.15, 0.1), px(hx + 0.15, 0.32)], 20, 160, fill=ink + (255,), width=width)
    frame.paste(layer, (int(center[0] - span), int(center[1] - span)), layer)
