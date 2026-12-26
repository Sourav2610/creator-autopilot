"""Shared parts for the hand-directed films in films/<name>/scene.py: seals, rings, a ship on a map, a storm, and
the Wall helper that keeps camera, tags and prints short to write. Every hit lands on a spoken word."""
import math, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hindi, skia, numpy as np
from engine import (HILITE, LOOKS, MUSTARD, RUST, BigText, Counter, Film, GeoMap, Item, PaperDoc, PenMark, Print, RegionFill,
                    Route, Stamp, StringLine, XMarker, clamp, draw_text, ease_in_out, ease_out_cubic, paint, partial_path, ramp, text_width)
INK, RED, GREY, CREAM = (30, 26, 22), (190, 24, 20), (62, 58, 54), (250, 246, 238)
LOOK = dict(LOOKS['wall'], board='cork.png', vignette=0.45, grain=0.012, grade=(1.10, 1.06, 1.02))


def ring(x, y, w, h, t, rgb=RED, width=40):
    m = PenMark('ellipse', x, y, w, h, t_in=t, dur=0.55, width=width, rgb=rgb)
    m.p = skia.Path()
    for i in range(91):
        a, k = -2.1 + 2 * math.pi * 1.1 * i / 90, 1 + 0.05 * i / 90
        (m.p.moveTo if i == 0 else m.p.lineTo)(math.cos(a) * w / 2 * k, math.sin(a) * h / 2 * k)
    return m


def silhouette():
    """Side view of the collier, bow to the left, keel at y=0; 1000 units long."""
    p = skia.Path()
    p.moveTo(-500, -78); p.lineTo(-470, 0); p.lineTo(470, 0); p.quadTo(500, -20, 505, -72)
    p.lineTo(440, -70); p.lineTo(-420, -62); p.close()
    p.addRect(skia.Rect.MakeLTRB(-300, -112, -225, -60)); p.addRect(skia.Rect.MakeLTRB(-312, -122, -213, -110))
    for x in (300, 352):
        p.addRect(skia.Rect.MakeLTRB(x, -150, x + 20, -60))
    for x in (-262, 405):
        p.addRect(skia.Rect.MakeLTRB(x, -210, x + 4, -60))
    for i in range(7):
        x = -190 + i * 70
        p.addRect(skia.Rect.MakeLTRB(x, -128, x + 8, -60)); p.addRect(skia.Rect.MakeLTRB(x + 26, -128, x + 34, -60))
        p.addRect(skia.Rect.MakeLTRB(x - 6, -132, x + 40, -126))
    p.addRect(skia.Rect.MakeLTRB(-195, -137, 268, -133))
    return p


SHIP = silhouette()


class Seal(Stamp):
    """A solid red seal: readable over any photo."""
    def draw(self, c, res, t):
        u = ramp(t, self.t_in, 0.14); a = self.fade(t) * min(1, u * 3)
        if a <= 0:
            return
        s = 1.7 - 0.7 * ease_out_cubic(u); w = text_width(res, self.text, self.size, 'cond') + self.size * 0.7; h = self.size * 1.5
        c.save(); c.translate(self.x, self.y); c.rotate(self.rot); c.scale(s, s)
        box = skia.Rect.MakeXYWH(-w / 2, -h / 2, w, h)
        c.drawRect(box.makeOffset(20, 45), paint((0, 0, 0), 0.5 * a, blur=40)); c.drawRect(box, paint(RED, a))
        c.drawRect(box.makeInset(self.size * 0.08, self.size * 0.08), paint(CREAM, 0.9 * a, stroke=self.size * 0.035))
        draw_text(c, res, self.text, 0, self.size * 0.36, self.size, 'cond', CREAM, a, 0, 'center'); c.restore()


class MapShip(Item):
    """The little ship that sails a map route and then is simply not there any more."""
    z = 40

    def __init__(self, path, t0, t1, gone):
        super().__init__(t0, sfx=False)
        self.path, self.t1, self.gone = path, t1, gone

    def draw(self, c, res, t):
        u = ramp(t, self.t_in, self.t1 - self.t_in)
        a = min(1, (t - self.t_in) * 5)
        if t > self.gone:
            k = (t - self.gone) / 0.7
            if k >= 1:
                return
            a = (1 - k) * (0.25 if int(t * 14) % 2 else 1)
        pm = skia.PathMeasure(self.path, False)
        pos = pm.getPosTan(pm.getLength() * u)[0]
        c.save(); c.translate(pos.x(), pos.y() - 60 + 14 * math.sin(t * 4)); c.rotate(3 * math.sin(t * 3)); c.scale(0.95, 0.95)
        c.save(); c.translate(10, 22); c.drawPath(SHIP, paint((0, 0, 0), 0.4 * a, blur=12)); c.restore()
        c.drawPath(SHIP, paint(CREAM, a, stroke=22)); c.drawPath(SHIP, paint((28, 30, 34), a))
        c.restore()


class Dashes(Item):
    """The part of the voyage that was planned but never finished."""
    z = 27

    def __init__(self, path, t0, dur):
        super().__init__(t0, sfx=False); self.path, self.dur = path, dur

    def draw(self, c, res, t):
        p = paint(CREAM, 0.9, stroke=34); p.setPathEffect(skia.DashPathEffect.Make([110, 90], 0))
        c.drawPath(partial_path(self.path, ease_in_out(ramp(t, self.t_in, self.dur))), p)


class Storm(Item):
    """A drawn storm: the overloaded ship climbing real wave slopes, with rain and lightning."""
    z = 10

    def __init__(self, x, y, w, h, t_in, t_sink, flashes):
        super().__init__(t_in, sfx=False)
        self.x, self.y, self.w, self.h, self.sink, self.flashes = x, y, w, h, t_sink, flashes
        rng = np.random.default_rng(5)
        self.rain = rng.random((260, 3))
        self.clouds = rng.random((26, 4))
        self.bolt = [(rng.uniform(-90, 90), i / 11) for i in range(12)]

    def bounds(self, res):
        return skia.Rect.MakeXYWH(self.x - self.w, self.y - self.h, 2 * self.w, 2 * self.h)

    def wave(self, x, t, k):
        amp = (330, 270, 230, 250)[k]; L = (2900, 2300, 1900, 2600)[k]; v = (1.5, 1.9, 2.3, 2.7)[k]
        q = 2 * math.pi * x / L + v * t + k * 1.7
        return amp * (math.sin(q) + 0.24 * math.sin(2 * q + 0.6) + 0.1 * math.sin(5.3 * q))

    def draw(self, c, res, t):
        W, H = self.w, self.h
        a = ease_out_cubic(ramp(t, self.t_in, 0.4))
        if a <= 0:
            return
        flash = max([math.exp(-(t - f) * 7) * (0.55 + 0.45 * math.cos((t - f) * 60)) for f in self.flashes if t >= f] or [0])
        c.save(); c.translate(self.x, self.y); c.rotate(-0.8)
        c.drawRect(skia.Rect.MakeXYWH(-W / 2 - 110, -H / 2 - 60, W + 220, H + 220), paint((0, 0, 0), 0.5 * a, blur=70))
        c.drawRect(skia.Rect.MakeXYWH(-W / 2 - 110, -H / 2 - 110, W + 220, H + 220), paint((236, 233, 226), a))
        c.clipRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H))
        lift = flash * 0.75
        top, low = [tuple(int(v + (235 - v) * lift) for v in q) for q in ((24, 34, 52), (118, 142, 160))]
        p = skia.Paint(); p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, H * 0.2)], [skia.Color(*top), skia.Color(*low)]))
        c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), p)
        for q in self.clouds:
            x = ((q[0] * W * 1.5 + t * 160 * (0.4 + q[3])) % (W * 1.5)) - W * 0.75
            c.drawOval(skia.Rect.MakeXYWH(x - 700, -H / 2 - 350 + q[1] * H * 0.3, 1500, 520 + 300 * q[2]), paint((9 + 90 * lift, 13 + 95 * lift, 22 + 105 * lift), 0.62, blur=110))
        if flash > 0.12:
            b = skia.Path(); b.moveTo(900, -H / 2)
            for dx, f in self.bolt:
                b.lineTo(900 + dx * 3 - 500 * f, -H / 2 + 120 + H * 0.5 * f)
            c.drawPath(b, paint((190, 215, 255), min(1, flash), stroke=80, blur=50)); c.drawPath(b, paint((255, 255, 255), min(1, flash * 1.3), stroke=22))
        down = ease_in_out(ramp(t, self.sink, 2.6))
        cols = ((70, 98, 118), (48, 74, 94), (30, 52, 70), (16, 32, 46))
        for k in range(4):
            base = H * (-0.06 + 0.12 * k)
            if k == 2:   # the ship sits between the waves, low in the water
                sx = -150 + 220 * math.sin(t * 0.5)
                y0, y1 = self.wave(sx - 900, t, 1), self.wave(sx + 900, t, 1)
                tilt = math.degrees(math.atan2(y1 - y0, 1800))
                c.save(); c.translate(sx, base + (y0 + y1) / 2 * 0.8 + 60 + 1150 * down); c.rotate(tilt + 24 * down); c.scale(4.3, 4.3)
                c.drawPath(SHIP, paint((5, 8, 12), 1)); c.drawPath(SHIP, paint((150, 176, 196), 0.35 + 0.5 * min(1, flash), stroke=2.2))
                if down < 0.5:
                    for wx in (-280, -262, -244, 330):
                        c.drawCircle(wx, -96, 4.5, paint((255, 206, 110), 1)); c.drawCircle(wx, -96, 15, paint((255, 190, 90), 0.45, blur=7))
                c.restore()
            path = skia.Path(); path.moveTo(-W / 2, H)
            pts = [(-W / 2 + i * W / 70, base + self.wave(-W / 2 + i * W / 70, t, k)) for i in range(71)]
            for q in pts:
                path.lineTo(*q)
            path.lineTo(W / 2, H); path.close()
            c.drawPath(path, paint(tuple(v + 60 * lift for v in cols[k]), 1))
            crest = skia.Path(); crest.moveTo(*pts[0])
            for q in pts[1:]:
                crest.lineTo(*q)
            c.drawPath(crest, paint((190, 208, 220), 0.55, stroke=20, blur=6))
        for q in self.rain:
            s = 0.5 + q[2]; y = ((q[1] * H + t * 7000 * s) % (H + 500)) - H / 2 - 250
            x = ((q[0] * W * 1.3 - t * 1500 * s) % (W * 1.3)) - W * 0.65
            c.drawLine(x, y, x - 75 * s, y + 340 * s, paint((205, 222, 236), 0.3 + 0.25 * q[2], stroke=11))
        c.restore()


class Wall:
    """One tall board and one camera. W(line, word) is the second a word is spoken; L/E are a line's start and end."""

    def __init__(self, doc, look=LOOK):
        self.doc, self.L, self.E, self.res = doc, doc.L, doc.E, doc.res()
        self.film = Film(doc.duration, fps=30, look=look)
        self.film.fade_in, self.film.fade_out = 0.0, 0.4
        self.add = self.film.add

    def W(self, i, word, nth=0):
        hits = [s for w, s, _ in self.doc.seg[i]['words'] if word in w]
        if len(hits) <= nth:
            raise SystemExit(f'line {i} has no word {word!r}: {[w for w, _, _ in self.doc.seg[i]["words"]]}')
        return hits[nth]

    def fit(self, text, size, room):
        return min(size, size * room / max(1, text_width(self.res, text, size, 'cond')))

    def tag(self, text, x, y, size, t, back=RED, room=4600, **kw):
        kw.setdefault('hit', 0.6)
        return self.add(BigText(text, x, y, self.fit(text, size, room), t, bar=back, bar_h=0.98,
                                rgb=CREAM if back in (RED, GREY) else INK, shadow=False, grunge=False, **kw))

    def shot(self, t, x, y, zoom, rot=0.0, radius=None, strength=0.25):
        self.film.shot(t, x, y + 380 / zoom, zoom, rot, radius, strength)

    def pr(self, key, x, y, w, t, rot=0.0, label=None, rgb=RED, **kw):
        p = self.add(Print(key, x, y, w, rot=rot, t_in=t, label=label, label_t=t + 0.45, label_rgb=rgb, **kw))
        p.hh = w * self.doc.meta[key]['h'] / self.doc.meta[key]['w']
        return p

    def seal(self, text, x, y, size, rot, t, t_out=None):
        return self.add(Seal(text, x, y, size=size, rot=rot, t_in=t, t_out=t_out))

    def string(self, p, q, t):
        self.add(StringLine(p, q, t_in=t, dur=0.7, sag=0.04, width=40, persist=True, sfx=False, z=5))

    def geo(self, name, x, y, width):
        """A map sheet centred on (x, y); returns it (sheet.place(name) gives a town's position on the wall)."""
        data = self.doc.map(name); a, b, c, d = data['frame']; k = width / (c - a)
        return self.add(GeoMap(data, k, origin=(x - (a + c) / 2 * k, y - (b + d) / 2 * k), t_in=-1))

    def ending(self, t, x, y, zoom, first, t1, second, t2):
        """Pull back to the whole wall, then the verdict and the question to the viewer."""
        self.film.shot(t, x, y, zoom, 0, 90000, 0.02)
        self.film.shot(self.film.duration, x, y, zoom * 1.09, 0, 90000, 0.02)
        room = 3150 / zoom
        for text, dy, size, at, back, rgb, hit in ((first, -700, 560, t1, RED, CREAM, 0.9), (second, 100, 420, t2, HILITE, INK, 0.5)):
            self.add(BigText(text, x, y + dy / zoom, self.fit(text, size / zoom, room), at, bar=back, bar_h=0.98, rgb=rgb,
                             shadow=False, grunge=False, z=90, hit=hit))
        return self.film
