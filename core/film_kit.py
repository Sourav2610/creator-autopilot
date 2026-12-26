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
        return self.add(BigText(text, x, y, self.fit(text, size, room), t, bar=back, bar_h=1.0,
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


class NightBay(Item):
    """Drawn night sea: an island prison with a turning light, and a small raft with three men that fades from sight."""
    z = 10

    def __init__(self, x, y, w, h, t_in, t_go, gone):
        super().__init__(t_in, sfx=False)
        self.x, self.y, self.w, self.h, self.go, self.gone = x, y, w, h, t_go, gone
        self.stars = np.random.default_rng(3).random((90, 3))

    def bounds(self, res):
        return skia.Rect.MakeXYWH(self.x - self.w, self.y - self.h, 2 * self.w, 2 * self.h)

    def draw(self, c, res, t):
        W, H = self.w, self.h
        a = ease_out_cubic(ramp(t, self.t_in, 0.4))
        if a <= 0:
            return
        c.save(); c.translate(self.x, self.y); c.rotate(0.6)
        c.drawRect(skia.Rect.MakeXYWH(-W / 2 - 110, -H / 2 - 60, W + 220, H + 220), paint((0, 0, 0), 0.5 * a, blur=70))
        c.drawRect(skia.Rect.MakeXYWH(-W / 2 - 110, -H / 2 - 110, W + 220, H + 220), paint((236, 233, 226), a))
        c.clipRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H))
        p = skia.Paint(); p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, 0)], [skia.Color(10, 16, 34), skia.Color(52, 78, 104)]))
        c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), p)
        for x, y, s in self.stars:
            c.drawCircle((x - 0.5) * W, -H / 2 + y * H * 0.36, 6 + 10 * s, paint((235, 240, 250), (0.35 + 0.4 * s) * (0.7 + 0.3 * math.sin(t * 3 + s * 40))))
        c.drawCircle(W * 0.3, -H * 0.36, 260, paint((226, 232, 238), 0.25, blur=120)); c.drawCircle(W * 0.3, -H * 0.36, 190, paint((236, 238, 232), 1))
        sea, tower = -H * 0.02, (-W * 0.13, -H * 0.19)
        swing = math.sin(t * 1.1) * 0.9                                  # the prison's light sweeps the water
        beam = skia.Path(); beam.moveTo(*tower)
        for d in (-0.09, 0.09):
            beam.lineTo(tower[0] + math.sin(swing + d) * H, tower[1] + math.cos(swing + d) * H * 0.8)
        beam.close()
        rock = skia.Path(); rock.moveTo(-W * 0.46, sea + 60)
        for x, y in ((-0.42, -0.05), (-0.34, -0.085), (-0.2, -0.1), (0.02, -0.1), (0.12, -0.075), (0.2, -0.03), (0.24, 0.02)):
            rock.lineTo(W * x, sea + H * y)
        rock.lineTo(W * 0.26, sea + 60); rock.close()
        dark = paint((9, 12, 18), 1)
        c.drawPath(rock, dark)
        c.drawRect(skia.Rect.MakeLTRB(-W * 0.33, sea - H * 0.145, W * 0.03, sea - H * 0.09), dark)
        c.drawRect(skia.Rect.MakeLTRB(tower[0] - 60, tower[1], tower[0] + 60, sea - H * 0.09), dark)
        c.drawRect(skia.Rect.MakeLTRB(W * 0.08, sea - H * 0.13, W * 0.1, sea - H * 0.05), dark)
        for i in range(13):
            c.drawRect(skia.Rect.MakeXYWH(-W * 0.32 + i * W * 0.026, sea - H * 0.127, 42, 62), paint((250, 206, 120), 0.9 if (i * 7) % 5 else 0.15))
        for k, col in enumerate(((36, 60, 82), (24, 44, 64), (15, 30, 46), (8, 18, 30))):
            base = sea + H * 0.13 * k + (0 if k else 30)
            wave = lambda x: (30 + 45 * k) * (math.sin(x / (420 + 160 * k) + t * (1 + 0.25 * k) + k) + 0.3 * math.sin(x / 170 + t * 1.7))
            if k == 2:
                u = ease_in_out(ramp(t, self.go, max(0.5, self.gone - self.go)))
                x, fade = -W * 0.26 + W * 0.42 * u, 1 - ramp(t, self.gone, 0.9)
                if fade > 0 and t >= self.go - 0.6:
                    c.save(); c.translate(x, base - 60 + wave(x)); c.rotate(math.degrees(math.atan2(wave(x + 300) - wave(x - 300), 600)))
                    k2 = 2.7 - 0.7 * u; c.scale(k2, k2)
                    man, rim = paint((6, 8, 12), fade), paint((170, 196, 214), 0.75 * fade, stroke=7)
                    raft = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(-330, -50, 660, 95), 48, 48)
                    for q, dx in enumerate((-200, 0, 200)):
                        lean = 18 * math.sin(t * 3.2 + q)
                        body = skia.Path(); body.moveTo(dx - 62, -30); body.quadTo(dx - 60 + lean, -190, dx + lean, -190); body.quadTo(dx + 60 + lean, -190, dx + 62, -30); body.close()
                        c.drawPath(body, man); c.drawPath(body, rim); c.drawCircle(dx + lean * 1.3, -228, 44, man); c.drawCircle(dx + lean * 1.3, -228, 44, rim)
                    for q, dx in enumerate((-120, 290)):
                        s = math.sin(t * 3.2 + q)
                        c.drawLine(dx, -140, dx - 90 + 110 * s, 80, paint((60, 48, 36), fade, stroke=20))
                    c.drawRRect(raft, paint((46, 52, 46), fade)); c.drawRRect(raft, rim)
                    c.restore()
            sheet, crest = skia.Path(), skia.Path()
            sheet.moveTo(-W / 2, H)
            for i in range(71):
                x = -W / 2 + i * W / 70
                sheet.lineTo(x, base + wave(x)); (crest.lineTo if i else crest.moveTo)(x, base + wave(x))
            sheet.lineTo(W / 2, H); sheet.close()
            c.drawPath(sheet, paint(col, 1)); c.drawPath(crest, paint((150, 180, 205), 0.4, stroke=14, blur=4))
        c.drawPath(beam, paint((255, 240, 190), 0.17, blur=40)); c.drawCircle(*tower, 55, paint((255, 244, 200), 1)); c.drawCircle(*tower, 170, paint((255, 230, 160), 0.5, blur=70))
        c.restore()


def plane():
    """Twin-engine airliner of the 1930s from above, nose towards +x, 1000 units long."""
    p = skia.Path()
    p.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(-480, -46, 420, 46), 46, 46))
    p.moveTo(170, -30); p.lineTo(90, -620); p.quadTo(40, -660, 10, -620); p.lineTo(-90, -30); p.close()
    p.moveTo(170, 30); p.lineTo(90, 620); p.quadTo(40, 660, 10, 620); p.lineTo(-90, 30); p.close()
    p.moveTo(-370, -20); p.lineTo(-420, -230); p.lineTo(-490, -230); p.lineTo(-480, -20); p.close()
    p.moveTo(-370, 20); p.lineTo(-420, 230); p.lineTo(-490, 230); p.lineTo(-480, 20); p.close()
    for y in (-215, 215):
        p.addRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(40, y - 44, 260, y + 44), 40, 40))
        p.addRect(skia.Rect.MakeLTRB(262, y - 105, 276, y + 105))
    p.setFillType(skia.PathFillType.kWinding)
    return p


PLANE = plane()


class MapPlane(MapShip):
    """A plane that flies a map route, turned the way it flies, and then flickers out."""
    def __init__(self, path, t0, t1, gone, size=1.0):
        super().__init__(path, t0, t1, gone)
        self.size = size

    def draw(self, c, res, t):
        a = min(1, (t - self.t_in) * 5)
        if t > self.gone:
            k = (t - self.gone) / 0.8
            if k >= 1:
                return
            a = (1 - k) * (0.25 if int(t * 14) % 2 else 1)
        pm = skia.PathMeasure(self.path, False)
        pos, way = pm.getPosTan(pm.getLength() * ramp(t, self.t_in, self.t1 - self.t_in))
        c.save(); c.translate(pos.x(), pos.y()); c.rotate(math.degrees(math.atan2(way.y(), way.x())) + 2 * math.sin(t * 2)); c.scale(self.size, self.size)
        c.save(); c.translate(40, 70); c.drawPath(PLANE, paint((0, 0, 0), 0.4 * a, blur=26)); c.restore()
        c.drawPath(PLANE, paint(CREAM, a, stroke=44)); c.drawPath(PLANE, paint((40, 44, 50), a)); c.restore()


class Panel(Item):
    """A dark instrument screen on the wall; subclasses draw inside it with (0, 0) at its middle."""
    z = 12
    back = (12, 24, 22)

    def __init__(self, x, y, w, h, t_in, rot=0.5):
        super().__init__(t_in, sfx=False)
        self.x, self.y, self.w, self.h, self.rot = x, y, w, h, rot

    def bounds(self, res):
        return skia.Rect.MakeXYWH(self.x - self.w, self.y - self.h, 2 * self.w, 2 * self.h)

    def draw(self, c, res, t):
        a = ease_out_cubic(ramp(t, self.t_in, 0.35))
        if a <= 0:
            return
        W, H = self.w, self.h
        c.save(); c.translate(self.x, self.y); c.rotate(self.rot)
        c.drawRect(skia.Rect.MakeXYWH(-W / 2 - 110, -H / 2 - 40, W + 220, H + 220), paint((0, 0, 0), 0.5 * a, blur=70))
        c.drawRect(skia.Rect.MakeXYWH(-W / 2 - 110, -H / 2 - 110, W + 220, H + 220), paint((222, 216, 202), a))
        c.clipRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H)); c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), paint(self.back, a))
        self.inside(c, res, t, a)
        c.restore()


class Signal(Panel):
    """A radio voice as a glowing line: it speaks between the `on` times and is flat after them."""
    def __init__(self, x, y, w, h, t_in, on, rot=0.5, rgb=(120, 255, 190)):
        super().__init__(x, y, w, h, t_in, rot)
        self.on, self.rgb = on, rgb

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        for i in range(1, 12):
            c.drawLine(-W / 2 + W * i / 12, -H / 2, -W / 2 + W * i / 12, H / 2, paint(self.rgb, 0.1 * a, stroke=8))
        for i in range(1, 6):
            c.drawLine(-W / 2, -H / 2 + H * i / 6, W / 2, -H / 2 + H * i / 6, paint(self.rgb, 0.1 * a, stroke=8))
        line = skia.Path()
        for i in range(241):
            u = i / 240; then = t - (1 - u) * 1.3              # new sound enters on the right
            live = max([min(1, (then - p) * 8, (q - then) * 8) for p, q in self.on if p < then < q] or [0])
            y = live * H * 0.36 * math.sin(then * 61) * (0.35 + 0.65 * abs(math.sin(then * 9.7))) * math.cos(then * 23.0) + 9 * math.sin(then * 90)
            (line.lineTo if i else line.moveTo)(-W / 2 + W * u, y)
        c.drawPath(line, paint(self.rgb, 0.45 * a, stroke=70, blur=38)); c.drawPath(line, paint((226, 255, 240), a, stroke=20))


class Sonar(Panel):
    """A sonar picture of the sea floor with a plane-shaped smudge that turns into a plain rock at `reveal`."""
    back = (54, 34, 12)

    def __init__(self, x, y, w, h, t_in, reveal, rot=-0.6):
        super().__init__(x, y, w, h, t_in, rot)
        self.reveal = reveal
        rng = np.random.default_rng(21)
        self.dots = rng.random((1500, 4))
        self.rock = [(math.cos(k / 24 * 6.283) * rng.uniform(0.72, 1.12), math.sin(k / 24 * 6.283) * rng.uniform(0.72, 1.12)) for k in range(24)]

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        sweep = ((t - self.t_in) * 0.55) % 1.25
        for x, y, s, v in self.dots:
            lit = 0.16 + 0.3 * v + 0.5 * max(0, 1 - abs(sweep - y) * 7)
            c.drawOval(skia.Rect.MakeXYWH((x - 0.5) * W, (y - 0.5) * H, 60 + 170 * s, 14 + 26 * s), paint((232, 160, 62), min(1, lit) * a))
        u = ease_in_out(ramp(t, self.reveal, 0.7))
        c.save(); c.rotate(-32)
        if u < 1:
            c.save(); c.scale(2.0, 2.0)
            c.save(); c.translate(-60, 70); c.drawPath(PLANE, paint((14, 8, 2), 0.8 * (1 - u) * a, blur=22)); c.restore()
            c.drawPath(PLANE, paint((244, 186, 96), 0.62 * (1 - u) * a, blur=34)); c.restore()
        if u > 0:
            p = skia.Path()
            for k, (x, y) in enumerate(self.rock):
                (p.lineTo if k else p.moveTo)(x * 1050, y * 620)
            p.close()
            c.save(); c.translate(-100, 150); c.drawPath(p, paint((14, 8, 2), 0.8 * u * a, blur=40)); c.restore()
            c.drawPath(p, paint((168, 112, 50), u * a, blur=20))
            c.save(); c.translate(-60, -70); c.scale(0.72, 0.62); c.drawPath(p, paint((226, 164, 84), 0.6 * u * a, blur=60)); c.restore()
            for k in range(4):
                c.drawLine(-700 + 330 * k, -330 + 90 * (k % 2), -520 + 330 * k, 330 - 70 * (k % 3), paint((90, 54, 18), 0.8 * u * a, stroke=26, blur=6))
        c.restore()
        c.drawRect(skia.Rect.MakeXYWH(-W / 2, (sweep - 0.5) * H, W, 34), paint((255, 226, 160), 0.6 * a, blur=16))
