"""Sample Short in the evidence-wall style: the 1911 Mona Lisa theft (facts: Wikipedia, Vincenzo Peruggia)."""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hindi  # noqa: E402,F401  (patches the engine for Devanagari)
import skia  # noqa: E402
from engine import (HILITE, LOOKS, MUSTARD, RUST, BigText, Counter, Film, GeoMap, PaperDoc, PenMark, Print, RegionFill,  # noqa: E402
                    Route, StringLine, XMarker)

INK, RED = (30, 26, 22), (186, 24, 20)
# brighter cork and a softer edge than the engine's default: phones are watched in daylight
LOOK = dict(LOOKS['wall'], board='cork.png', vignette=0.4, grain=0.01, grade=(1.12, 1.09, 1.05))


def ring(x, y, w, h, t):
    """A smooth pen circle (the engine's own one shakes at this size)."""
    mark = PenMark('ellipse', x, y, w, h, t_in=t, dur=0.7, width=34, rgb=RED)
    mark.p = skia.Path()
    for i in range(91):
        a = -2.1 + 2 * math.pi * 1.1 * i / 90
        k = 1 + 0.05 * i / 90
        (mark.p.moveTo if i == 0 else mark.p.lineTo)(math.cos(a) * w / 2 * k, math.sin(a) * h / 2 * k)
    return mark


def build_film(doc):
    L, E, W = doc.L, doc.E, doc.W
    film = Film(doc.duration, fps=30, look=LOOK)
    add = film.add

    def shot(t, x, y, zoom, rot=0.0, radius=None, strength=0.22):
        # everything sits 160 px higher than centre: the captions need the space below
        film.shot(t, x, y + 570 / zoom, zoom, rot, radius, strength)

    def card(text, x, y, size, t, **kw):
        add(BigText(text, x, y, size, t, bar=HILITE, bar_h=0.98, rgb=INK, shadow=False, **kw))

    def tag(text, x, y, size, t, rgb=RED):
        add(BigText(text, x, y, size, t, bar=rgb, bar_h=0.98, shadow=False, grunge=False, hit=0.7))

    europe = add(GeoMap(doc.map('europe'), 30000))
    paris, florence = europe.place('Paris'), europe.place('Florence')
    label = dict(size=2.4, label_size=170)

    # 1 date and place
    card('21 अगस्त 1911', 0, -3900, 820, L(1) - 0.1, type_on=0.6)
    add(RegionFill(europe, ['France'], RUST, W(1, 'पेरिस') - 0.1, to_rgb=MUSTARD, t_change=L(9) + 0.6))
    add(XMarker(*paris, 'पेरिस', t_in=W(1, 'पेरिस'), side='right', **label))
    shot(0.0, 0, -3900, 0.95, -1.0)
    shot(W(1, 'पेरिस') - 0.2, 0, -3300, 0.8, -0.5)
    shot(E(1), -500, -2100, 0.78, 0.2)

    # 2 the painting, on a closed day
    add(Print('P01', 0, -9400, 2500, rot=-1.4, t_in=L(2) + 0.1, label='मोना लिसा', label_t=W(3, 'मोना')))
    add(StringLine(paris, (0, -7600), t_in=L(2), dur=0.7, sag=0.03, width=18, persist=True))
    tag('म्यूज़ियम बंद', 0, -7900, 560, W(2, 'बंद') - 0.1)
    shot(L(2) + 0.9, 0, -9000, 0.98, 0.4)
    shot(E(2), 60, -9500, 1.12, 0.8)

    # 3-4 the empty wall
    add(Print('P02', 4300, -9400, 2700, rot=1.3, t_in=W(3, 'दीवार') - 0.1))
    add(StringLine((1200, -10900), (4300, -11100), t_in=W(3, 'लेकर'), dur=0.6, sag=0.08, width=18, persist=True))
    tag('चोरी', 4300, -8900, 1000, W(3, 'बाहर') - 0.1)
    card('22 अगस्त', 4300, -6500, 680, L(4) - 0.05, type_on=0.4)
    shot(W(3, 'मोना') + 0.3, 100, -9400, 1.0, 0.2)
    shot(W(3, 'लेकर') + 0.5, 4250, -9500, 1.0, -0.6)
    shot(E(3) + 0.1, 4300, -9200, 1.08, -0.9)
    shot(L(4) + 0.6, 4300, -8300, 0.9, 0.0)

    # 5-6 the search goes wrong
    add(Counter(8500, -10700, 1500, 60, W(5, 'साठ') - 0.2, dur=0.8, suffix='+', caption='पुलिसवाले'))
    add(PaperDoc(8500, -7900, 2500, 2900, rot=-1.6, t_in=L(6) + 0.05, rows=11, row_start=0.42,
                 header=(('पूछताछ', 420, 'cond'), ('पाब्लो पिकासो', 300, 'cond'))))
    add(ring(8500, -8260, 2200, 540, W(6, 'पिकासो')))
    shot(L(5) + 0.7, 8500, -10500, 0.95, 0.4)
    shot(E(5), 8500, -10350, 1.02, 0.6)
    shot(L(6) + 0.7, 8500, -8200, 1.05, -0.4)
    shot(E(6), 8500, -8350, 1.18, -0.8)

    # 7-8 the man
    add(Print('P03', 12700, -9400, 2800, rot=1.5, t_in=W(7, 'विन्चेंज़ो') - 0.15, label='विन्चेंज़ो पेरुजिया', label_t=W(7, 'विन्चेंज़ो') + 0.2))
    add(StringLine((5600, -10900), (12700, -10800), t_in=L(7), dur=0.8, sag=0.05, width=20, persist=True))
    add(ring(12700, -9700, 1900, 2100, W(7, 'पहले')))
    card('पेंटिंग यहीं थी', 12700, -6700, 620, W(8, 'पेंटिंग') - 0.05, type_on=0.5)
    shot(L(7) + 0.6, 11000, -9800, 0.7, 0.2)
    shot(W(7, 'विन्चेंज़ो') + 0.5, 12700, -9300, 1.0, 0.6)
    shot(E(7), 12700, -9450, 1.14, 1.0)
    shot(W(8, 'पेंटिंग') + 0.4, 12700, -7900, 0.92, -0.2)
    shot(E(8), 12700, -7800, 0.98, -0.5)

    # 9 the train to Italy
    add(Route(paris, florence, t_in=W(9, 'ट्रेन') - 0.2, dur=1.4, bend=0.18, width=46))
    add(RegionFill(europe, ['Italy'], RUST, W(9, 'इटली') - 0.1))
    add(XMarker(*florence, 'फ़्लोरेंस', t_in=W(9, 'फ़्लोरेंस') - 0.2, side='left', **label))
    card('2 साल बाद', 0, 3700, 700, L(9) + 0.1, type_on=0.4)
    shot(L(9) + 0.9, 0, 300, 0.62, 0.0)
    shot(E(9), 100, 700, 0.68, 0.4)

    # 10 found
    add(Print('P04', 0, 6700, 3000, rot=-1.2, t_in=L(10) + 0.05, label='दिसंबर 1913', label_t=L(10) + 0.3))
    add(StringLine(florence, (0, 4900), t_in=L(10), dur=0.6, sag=0.04, width=18, persist=True))
    tag('मिल गई', 0, 5300, 800, W(10, 'मिल') - 0.1, (24, 112, 52))
    shot(L(10) + 0.8, 0, 6600, 0.95, -0.3)
    shot(E(10) + 0.2, 0, 6700, 1.02, 0.2)
    shot(film.duration, 5600, -2200, 0.235, 0.0, radius=26000, strength=0.05)
    film.fade_in, film.fade_out = 0.3, 0.8
    return film
