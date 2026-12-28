"""The Mary Celeste, 1872: a sound ship with nobody aboard, nine empty barrels and a boat that was never seen again."""
from kit import *  # noqa: F401,F403


def brig(c, a, full=True, hull=(8, 11, 16), sail=(214, 208, 190), rim=(170, 194, 212)):
    """Side view of the two-masted brigantine, bow to the right, waterline at y=0, 1000 units long. full=False: sails mostly gone."""
    body = skia.Path(); body.moveTo(-430, -95); body.lineTo(-400, 25); body.lineTo(330, 25); body.quadTo(400, -20, 440, -105); body.quadTo(0, -55, -430, -95); body.close()
    spar = paint(hull, a, stroke=9)
    for x0, y0, x1, y1 in ((-150, -70, -150, -590), (170, -70, 170, -610), (430, -100, 610, -170), (-150, -150, -470, -160), (-150, -430, -380, -520)):
        c.drawLine(x0, y0, x1, y1, spar)
    ropes = paint(hull, 0.8 * a, stroke=3)
    for x0, y0, x1, y1 in ((170, -600, 605, -168), (-150, -580, 170, -330), (-150, -580, -420, -95), (170, -600, 60, -75), (170, -450, 430, -100)):
        c.drawLine(x0, y0, x1, y1, ropes)
    sails = []
    for y0, y1, w0, w1 in ((-590, -500, 80, 105), (-490, -380, 112, 135), (-370, -235, 140, 160), (-225, -100, 160, 170)):
        c.drawLine(170 - w0 - 12, y0, 170 + w0 + 12, y0, spar)
        if full or y0 == -490:
            s = skia.Path(); s.moveTo(170 - w0, y0); s.lineTo(170 + w0, y0); s.quadTo(170 + w1 + 22, (y0 + y1) / 2, 170 + w1, y1); s.quadTo(170, y1 - 24, 170 - w1, y1); s.close(); sails.append(s)
    for pts in ([(-158, -160), (-158, -425), (-375, -510), (-460, -168)],) if full else ():
        s = skia.Path(); s.moveTo(*pts[0]); [s.lineTo(*q) for q in pts[1:]]; s.close(); sails.append(s)
    for x0, y0, x1, y1, x2, y2 in ((225, -520, 590, -172, 260, -190), (240, -390, 470, -135, 250, -120))[:2 if full else 1]:
        s = skia.Path(); s.moveTo(x0, y0); s.lineTo(x1, y1); s.quadTo((x1 + x2) / 2, y2 - 10, x2, y2); s.close(); sails.append(s)
    for s in sails:
        c.drawPath(s, paint(sail, a)); c.drawPath(s, paint(hull, 0.5 * a, stroke=4))
    c.drawPath(body, paint(hull, a)); c.drawPath(body, paint(rim, 0.55 * a, stroke=4))


class MapBrig(MapShip):
    """The brigantine sailing a route on the map; flip when it goes left to right is not needed, she sails east."""
    def __init__(self, path, t0, t1, size=0.9, full=True):
        super().__init__(path, t0, t1, 1e9); self.size, self.full = size, full

    def draw(self, c, res, t):
        pm = skia.PathMeasure(self.path, False); a = min(1, (t - self.t_in) * 5)
        pos = pm.getPosTan(pm.getLength() * ramp(t, self.t_in, self.t1 - self.t_in))[0]
        c.save(); c.translate(pos.x(), pos.y() + 12 * math.sin(t * 3)); c.rotate((2 if self.full else 5) * math.sin(t * 2.2)); c.scale(self.size, self.size)
        c.drawOval(skia.Rect.MakeXYWH(-430, -10, 880, 90), paint((0, 0, 0), 0.4 * a, blur=26)); brig(c, a, self.full, sail=CREAM); c.restore()


class Sea(Panel):
    """Moonlit sea with the ship under her last sails. With `leave`, a small boat of ten rows away and is gone at `gone`."""
    back = (12, 20, 38)

    def __init__(self, x, y, w, h, t_in, leave=None, gone=1e9, rot=0.6):
        super().__init__(x, y, w, h, t_in, rot)
        self.leave, self.gone, self.stars = leave, gone, np.random.default_rng(9).random((80, 3))

    def wave(self, x, t, k):
        return (40 + 34 * k) * (math.sin(x / (430 + 150 * k) + t * (0.9 + 0.25 * k) + k) + 0.3 * math.sin(x / 180 + t * 1.6))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        p = skia.Paint(); p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, H * 0.15)], [skia.Color(12, 20, 40), skia.Color(84, 112, 136)]))
        c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), p)
        for x, y, s in self.stars:
            c.drawCircle((x - 0.5) * W, -H / 2 + y * H * 0.4, 6 + 10 * s, paint((235, 240, 250), (0.3 + 0.4 * s) * (0.7 + 0.3 * math.sin(t * 3 + s * 40))))
        mx, my = -W * 0.27, -H * 0.33
        c.drawCircle(mx, my, 420, paint((226, 232, 238), 0.25, blur=130)); c.drawCircle(mx, my, 230, paint((238, 240, 232), 1))
        for k, col in enumerate(((52, 82, 106), (32, 56, 78), (18, 36, 54), (9, 20, 32))):
            base = H * (0.12 + 0.115 * k)
            if k == 1:
                x = -330 + 60 * math.sin(t * 0.5)
                c.save(); c.translate(x, base + 60 + self.wave(x, t, 1)); c.rotate(3.2 * math.sin(t * 1.1)); c.scale(4.0, 4.0); brig(c, 1, False); c.restore()
            if k == 2 and self.leave is not None:
                u = ease_in_out(ramp(t, self.leave, max(1.0, min(6.0, self.gone - self.leave)))); fade = min(1, (t - self.leave + 0.3) * 4) * (1 - ramp(t, self.gone, 0.9))
                x = W * (0.12 - 0.30 * u)
                if t > self.leave - 0.3 and fade > 0:
                    man, rim = paint((5, 7, 11), fade), paint((196, 216, 230), 0.8 * fade, stroke=8)
                    c.save(); c.translate(x, base - 40 + self.wave(x, t, 2)); c.rotate(4 * math.sin(t * 1.9)); c.scale(2.2, 2.2)
                    for q in range(10):       # ten people: one of them small
                        dx, small = -290 + 64 * q, q == 5
                        top = -118 if small else -178 - 14 * math.sin(q * 2.1)
                        lean = 10 * math.sin(t * 3 + q * 0.4)
                        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(dx - 27 + lean * 0.4, top, dx + 27 + lean * 0.4, 0), 24, 24), man)
                        c.drawCircle(dx + lean, top - 22, 19 if small else 25, man); c.drawCircle(dx + lean, top - 22, 19 if small else 25, rim)
                    hull = skia.Path(); hull.moveTo(-390, -70); hull.lineTo(-320, 60); hull.lineTo(320, 60); hull.lineTo(400, -80); hull.quadTo(0, -30, -390, -70); hull.close()
                    c.drawPath(hull, paint((58, 44, 32), fade)); c.drawPath(hull, rim)
                    for q in (-190, 40, 240):
                        s = math.sin(t * 3); c.drawLine(q, -30, q - 60 + 120 * s, 130, paint((120, 98, 70), fade, stroke=14))
                    c.restore()
            sheet, crest = skia.Path(), skia.Path(); sheet.moveTo(-W / 2, H)
            for i in range(71):
                x = -W / 2 + i * W / 70; y = base + self.wave(x, t, k)
                sheet.lineTo(x, y); (crest.lineTo if i else crest.moveTo)(x, y)
            sheet.lineTo(W / 2, H); sheet.close()
            c.drawPath(sheet, paint(col, 1)); c.drawPath(crest, paint((170, 196, 214), 0.45, stroke=14, blur=4))


class Sword(Panel):
    """The sheathed captain's sword as the inquiry saw it: dark spots, a question, and then only spots."""
    back = (206, 192, 164)

    def __init__(self, x, y, w, h, t_in, spots, clean, rot=-0.7):
        super().__init__(x, y, w, h, t_in, rot); self.spots, self.clean = spots, clean

    def inside(self, c, res, t, a):
        c.save(); c.rotate(-24); c.scale(1.12, 1.12)
        blade = skia.Path(); blade.moveTo(-1500, -95); blade.quadTo(600, -150, 2350, 60); blade.quadTo(600, 110, -1500, 95); blade.close()
        c.save(); c.translate(50, 110); c.drawPath(blade, paint((0, 0, 0), 0.45 * a, blur=40)); c.restore()
        c.drawPath(blade, paint((150, 156, 160), a)); c.drawPath(blade, paint((50, 54, 58), a, stroke=22))
        c.drawLine(-1450, -10, 1700, 0, paint((226, 230, 232), 0.8 * a, stroke=22))
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(-1590, -360, -1470, 360), 60, 60), paint((150, 112, 44), a))
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(-2350, -110, -1580, 110), 90, 90), paint((48, 34, 24), a))
        for i in range(6):
            c.drawLine(-2230 + 115 * i, -105, -2180 + 115 * i, 105, paint((150, 112, 44), a, stroke=18))
        c.drawCircle(-2390, 0, 160, paint((150, 112, 44), a))
        u, v = ramp(t, self.spots, 0.4), ease_in_out(ramp(t, self.clean, 0.6))
        col = tuple(int(p + (q - p) * v) for p, q in zip((104, 22, 18), (132, 98, 62)))
        for x, y, r in ((-700, 10, 95), (-420, -30, 58), (60, 24, 120), (330, -24, 66), (760, 18, 90), (1080, 6, 52)):
            c.drawOval(skia.Rect.MakeXYWH(x - r * 1.5 * u, y - r * 0.8 * u, r * 3 * u, r * 1.6 * u), paint(col, 0.92 * a, blur=8))
        c.restore()


class Hold(Panel):
    """The ship cut across: barrels to the deck beams, nine of them empty, vapour gathering under the hatch."""
    back = (20, 30, 48)

    def __init__(self, x, y, w, h, t_in, empty, vapour, burst, rot=0.5):
        super().__init__(x, y, w, h, t_in, rot); self.empty, self.vapour, self.burst = empty, vapour, burst
        self.puffs = np.random.default_rng(14).random((46, 4))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        deck, floor, half = -H * 0.16, H * 0.43, W * 0.45
        hull = skia.Path(); hull.moveTo(-half, deck - 500); hull.lineTo(-half, deck + 900); hull.cubicTo(-half, floor - 300, -half * 0.55, floor, 0, floor)
        hull.cubicTo(half * 0.55, floor, half, floor - 300, half, deck + 900); hull.lineTo(half, deck - 500)
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, H * 0.1, W / 2, H / 2), paint((20, 50, 72), a))
        c.drawPath(hull, paint((44, 30, 20), a)); c.drawPath(hull, paint((112, 78, 48), a, stroke=170)); c.drawPath(hull, paint((60, 40, 26), a, stroke=20))
        R, n, count = 262, 0, 0
        lit = ease_out_cubic(ramp(t, self.empty, 0.5))
        for row in range(7):
            y = floor - 400 - row * R * 1.76
            wide = (3, 5, 6, 7, 8, 8, 8)[row]
            for i in range(wide):
                x = (i - (wide - 1) / 2) * R * 2.04; n += 1
                bare = n in (5, 12, 16, 20, 25, 30, 33, 39, 44)
                wood = (132, 92, 54)
                c.drawCircle(x, y, R, paint((54, 34, 20), a)); c.drawCircle(x, y, R - 22, paint(wood, a))
                for q in (-0.5, 0, 0.5):
                    h = math.sqrt(1 - q * q) * (R - 26); c.drawLine(x + q * R, y - h, x + q * R, y + h, paint((86, 56, 32), a, stroke=12))
                c.drawCircle(x, y, R - 30, paint((62, 62, 64), a, stroke=26))
                if bare and lit > 0:
                    count += 1
                    c.drawCircle(x, y, R - 40, paint((14, 10, 8), 0.86 * lit * a)); c.drawCircle(x, y, R - 12, paint((226, 44, 34), lit * a, stroke=44))
        gap = 760
        for s in (-1, 1):
            c.drawRect(skia.Rect.MakeLTRB(min(s * gap, s * half), deck - 70, max(s * gap, s * half), deck + 70), paint((136, 96, 58), a))
            c.drawRect(skia.Rect.MakeLTRB(s * gap - 50, deck - 230, s * gap + 50, deck + 70), paint((96, 64, 38), a))
        up = 0.16 * math.exp(-max(0, t - self.burst) * 2.5) * abs(math.sin((t - self.burst) * 14)) if t > self.burst else 0   # a rattle only: the real main hatch was found shut
        c.save(); c.translate(900 * up, deck - 260 - 620 * up); c.rotate(38 * up); c.drawRect(skia.Rect.MakeLTRB(-gap - 80, -60, gap + 80, 60), paint((168, 120, 72), a)); c.restore()
        for px, tall in ((-1750, 1.0),):                      # the captain, looking down at the hatch
            m = paint((8, 10, 14), a); k = 1.0 * tall; back = -160 * up
            c.save(); c.translate(px + back, deck - 70); c.scale(k, k)
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(-150, -820, 150, -300), 110, 110), m)
            for s in (-70, 70):
                c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(s - 55, -380, s + 55, 0), 40, 40), m)
            c.drawCircle(20, -950, 125, m); c.drawRect(skia.Rect.MakeLTRB(-120, -1080, 170, -1020), m); c.drawRect(skia.Rect.MakeLTRB(-90, -1170, 130, -1050), m)
            c.drawLine(110, -700, 430, -560, paint((8, 10, 14), a, stroke=80))
            c.drawCircle(440, -470, 260, paint((255, 206, 110), 0.35 * a, blur=90)); c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(380, -560, 500, -390), 24, 24), paint((255, 222, 140), a)); c.restore()
        v = ramp(t, self.vapour, 1.4)
        if v > 0:
            for x, y, s, q in self.puffs:
                f = (y + (t - self.vapour) * (0.16 + 0.2 * q)) % 1.0
                span = 0.35 + 0.65 * v; px = (x - 0.5) * (2 * half * 0.72 if f < 0.45 else 1500 + 1700 * max(0, f - 0.55))
                py = floor - 1500 - f * (H * 0.40) * span
                c.drawCircle(px, py, 190 + 230 * s, paint((198, 226, 176), 0.30 * v * math.sin(math.pi * min(1, f + 0.08)) * a, blur=90))
        if t > self.burst:
            g = math.exp(-(t - self.burst) * 2.2); c.drawCircle(0, deck + 1100, 1100, paint((255, 214, 130), 0.55 * g * a, blur=300))


class Blast(Panel):
    """The 2006 model: a box of paper cubes, a ball of burning gas, and cubes that are still clean."""
    back = (34, 38, 46)

    def __init__(self, x, y, w, h, t_in, fire, rot=-0.6):
        super().__init__(x, y, w, h, t_in, rot); self.fire = fire

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; base = H * 0.36
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, base, W / 2, H / 2), paint((70, 62, 54), a))
        c.drawRect(skia.Rect.MakeLTRB(-2350, base - 2050, 2350, base), paint((92, 70, 48), a))
        k = t - self.fire; live = 0 if k < 0 else min(1, k * 9) * math.exp(-max(0, k - 0.75) * 3.2)
        for row in range(3):
            for i in range(7 - row):
                x = (i - (6 - row) / 2) * 610; y = base - 60 - 560 * row
                jump = 40 * math.exp(-max(0, k) * 4) * math.sin(k * 40 + i) if k > 0 else 0
                box = skia.Rect.MakeLTRB(x - 270, y - 530 + jump, x + 270, y + jump)
                c.drawRect(box, paint((232, 226, 210), a)); c.drawRect(skia.Rect.MakeLTRB(x + 150, y - 530 + jump, x + 270, y + jump), paint((196, 188, 168), a)); c.drawRect(box, paint((120, 110, 92), a, stroke=16))
        for x0, x1 in ((-2470, -2350), (2350, 2470)):
            c.drawRect(skia.Rect.MakeLTRB(x0, base - 2150, x1, base), paint((150, 108, 66), a))
        c.drawRect(skia.Rect.MakeLTRB(-2470, base - 60, 2470, base + 70), paint((150, 108, 66), a))
        if live > 0.01:
            grow = ease_out_cubic(ramp(t, self.fire, 0.7)); top = base - 1500 - 2300 * grow
            for n, (r, col) in enumerate(((1750, (214, 70, 18)), (1300, (250, 138, 32)), (820, (255, 214, 96)), (430, (255, 250, 224)))):
                for q in range(5):
                    x = math.sin(q * 2.4 + t * 5 + n) * (900 - 170 * n) * grow; y = top + (base - 1200 - top) * q / 4 + 90 * math.sin(t * 13 + q)
                    c.drawCircle(x, y, r * (0.45 + 0.4 * grow) * (0.7 + 0.1 * q), paint(col, 0.5 * live * a, blur=130 - 22 * n))


def build_film(doc):
    w = Wall(doc); W, L, E, shot, tag, pr, add = w.W, w.L, w.E, w.shot, w.tag, w.pr, w.add
    A, B = -4700, 4900
    note = lambda x, y, t: tag('चित्रण', x, y, 330, t, room=1300, hit=0.0)
    # 1. a sound ship, and nobody
    pr('amazon', A, 0, 8200, -1, -0.5)
    nobody = W(1, 'इंसान')
    shot(0, A + 300, 300, 1.15, 0.8); shot(W(1, 'खाना'), A, 100, 0.74, 0.1); shot(W(1, 'नाविकों'), A, 200, 0.66, -0.3)
    tag('6 महीने का खाना', A, -2050, 800, W(1, '6') - 0.05, HILITE, 5200, t_out=L(2)); tag('नाविकों का सामान', A, 1150, 800, W(1, 'नाविकों') - 0.05, HILITE, 4600, t_out=nobody - 0.2)
    w.seal('इंसान: 0', A, 1250, 1050, -7, nobody + 0.02, t_out=L(2) + 0.2); shot(E(1), A, 200, 0.62, -0.7)
    # 2. her name and the voyage
    tag('MARY CELESTE', A, -3500, 1250, W(2, 'मैरी') - 0.1, HILITE, 5300); tag('1861 की पेंटिंग', A + 1500, 2150, 380, W(2, 'मैरी'), GREY, 2600, hit=0.0)
    shot(W(2, 'मैरी') + 0.1, A, -900, 0.6, 0.3); shot(W(2, 'सेलेस्ट') + 0.45, A, -900, 0.62, 0.5)
    atl = w.geo('atl', B, 700, 8800); ny, gen = atl.place('New York'), atl.place('Genoa')
    way = skia.Path(); way.moveTo(*ny); way.cubicTo(ny[0] + 2200, ny[1] + 500, gen[0] - 2600, gen[1] + 1500, gen[0] - 1250, gen[1] + 830); way.quadTo(gen[0] - 300, gen[1] + 700, *gen)
    out = W(2, 'नवंबर')
    tag('7 नवंबर 1872', ny[0] + 1650, ny[1] - 1350, 620, out - 0.05, HILITE, 3300); shot(out + 0.35, ny[0] + 1050, ny[1] + 100, 0.85, -0.4, strength=0.1); shot(W(2, 'न्यूयॉर्क') + 0.25, ny[0] + 1150, ny[1] + 200, 0.95, 0.1, strength=0.1)
    add(RegionFill(atl, ['United States of America'], (92, 116, 104), W(2, 'न्यूयॉर्क') - 0.1)); add(RegionFill(atl, ['Italy'], RUST, W(2, 'इटली') - 0.1))
    for spot, name, dx, dy in ((ny, 'न्यूयॉर्क', 900, 1050), (gen, 'इटली', -750, -800)):
        add(XMarker(*spot, None, t_in=W(2, name) - 0.1, size=3.0)); tag(name, spot[0] + dx, spot[1] + dy, 480, W(2, name) - 0.05, HILITE, 2000)
    add(Dashes(way, W(2, 'न्यूयॉर्क') + 0.2, 1.2)); add(MapBrig(partial_path(way, 0.55), out + 0.2, L(4) + 1, 0.95))
    shot(W(2, 'के') + 0.25, B, 500, 0.47, 0.1, strength=0.1); shot(E(2) + 0.05, B, 500, 0.49, 0.3, strength=0.1)
    # 3. ten people
    y = 8000
    add(Counter(A, y - 2650, 1700, 10, W(3, '10') - 0.1, dur=0.3, caption='लोग', t_out=W(3, 'कप्तान') - 0.3))
    pr('briggs', A - 1950, y, 3300, L(3) - 0.2, -1.2, 'कप्तान ब्रिग्स', GREY); pr('sarah', A + 1900, y - 100, 3100, L(3), 1.1, 'सारा', GREY)
    pr('sophia', A - 1850, y + 5200, 3200, W(3, 'साल') - 0.5, 0.9, 'सोफ़िया, 2 साल', RED); pr('mate', A + 1900, y + 5300, 2900, W(3, '7') - 0.5, -1.0, 'नाविक रिचर्डसन', GREY)
    shot(L(3) + 0.55, A, y - 700, 0.56, 0.3); shot(W(3, 'ब्रिग्स'), A - 1800, y + 800, 0.86, -0.6); shot(W(3, 'उनकी') + 0.05, A - 1800, y + 800, 0.88, -0.7); shot(W(3, 'पत्नी') + 0.15, A + 1800, y + 850, 0.86, 0.5)
    shot(W(3, 'बेटी') - 0.05, A - 1750, y + 5900, 0.88, -0.5); shot(W(3, 'नाविक'), A, y + 3900, 0.46, 0.2); shot(E(3) + 0.05, A, y + 3900, 0.47, 0.1)
    # 4. the drifting ship
    pr('engraving', B, 9300, 7800, L(4) - 0.35, 0.7)
    shot(L(4) + 0.55, B, 9200, 0.62, -0.4); tag('4 दिसंबर 1872', B, 5500, 850, W(4, '4') + 0.1, HILITE, 5000, t_out=W(4, 'देखा'))
    shot(W(4, 'देखा'), B, 9200, 0.68, 0.2); shot(W(4, 'अकेला'), B - 200, 9700, 0.95, -0.7, radius=2200, strength=0.45); tag('अकेला', B, 11350, 800, W(4, 'अकेला') - 0.05, room=3000)
    shot(E(4) + 0.05, B - 200, 9800, 1.02, -1.1, radius=2000, strength=0.5)
    # 5. everything still in its place
    pr('desk', A, 18900, 7200, L(5) - 0.35, -0.7, 'कप्तान का असली डेस्क', GREY)
    shot(L(5) + 0.55, A, 18700, 0.6, 0.4); shot(W(5, 'कपड़े'), A, 18900, 0.7, -0.2)
    tag('कपड़े: वहीं', A, 16500, 720, W(5, 'कपड़े') - 0.1, HILITE, 4200); tag('खिलौने: वहीं', A, 20600, 720, W(5, 'खिलौने') - 0.1, HILITE, 4200); shot(E(5) + 0.05, A, 18900, 0.76, -0.6)
    # 6. the boat and the ten
    add(Sea(B, 18600, 6800, 8400, L(6) - 0.35)); note(B + 1500, 22350, L(6))
    shot(L(6) + 0.55, B, 18300, 0.62, 0.4, strength=0.05); tag('नाव: ग़ायब', B, 15600, 850, W(6, 'नाव') - 0.05, room=4600)
    shot(W(6, 'और'), B, 18500, 0.7, -0.2, strength=0.05); tag('10 लोग: ग़ायब', B, 20800, 900, W(6, '10') - 0.05, room=5200)
    w.film.cue('boom', W(6, '10') + 0.1, 0.9); shot(L(7) - 0.1, B, 18700, 0.77, -0.7, radius=2600, strength=0.5)
    # 7. nine days with nobody at the wheel
    azo = w.geo('azo', A, 27100, 8800); sm, fd, gib = (azo.place(n) for n in ('Santa Maria', 'Found', 'Gibraltar'))
    drift = skia.Path(); drift.moveTo(*sm); drift.cubicTo(sm[0] + 600, sm[1] - 700, fd[0] - 700, fd[1] + 600, *fd)
    shot(L(7) + 0.55, sm[0] + 1100, sm[1] - 100, 0.95, 0.4, strength=0.1)
    add(XMarker(*sm, None, t_in=W(7, 'नवंबर'), side='left', size=2.8)); tag('25 नवंबर', sm[0] + 100, sm[1] + 900, 520, W(7, 'नवंबर') - 0.05, HILITE, 2200)
    add(Dashes(drift, W(7, 'यानी'), 1.6)); add(MapBrig(drift, W(7, 'यानी'), E(7), 0.8, full=False)); add(XMarker(*fd, None, t_in=W(7, 'जहाज़'), side='right', size=2.8)); tag('4 दिसंबर', fd[0] + 100, fd[1] + 900, 520, W(7, 'जहाज़') - 0.05, HILITE, 2200)
    mid = ((sm[0] + fd[0]) / 2 + 400, (sm[1] + fd[1]) / 2)
    add(Counter(mid[0] - 400, mid[1] - 1450, 1300, 9, W(7, '9') - 0.1, dur=0.4, caption='दिन, शायद खाली', t_out=L(8) - 0.4)); shot(W(7, '9') + 0.1, mid[0] - 350, mid[1] - 350, 0.93, -0.3, strength=0.1); shot(E(7) + 0.05, mid[0] - 300, mid[1] - 300, 0.97, -0.6, strength=0.1)
    # 8. the inquiry
    add(XMarker(*gib, None, t_in=L(8), size=3.0)); tag('जिब्राल्टर', gib[0] - 900, gib[1] - 850, 560, L(8) + 0.05, HILITE, 2400); shot(L(8) + 0.35, gib[0] - 700, gib[1], 0.9, 0.3); shot(W(8, 'में'), gib[0] - 700, gib[1], 0.95, 0.4)
    pr('judge', B, 28100, 5600, W(8, 'बैठी') - 0.35, 0.8, 'जज कॉक्रेन', GREY); shot(W(8, 'बैठी') + 0.25, B, 27800, 0.72, -0.3); shot(W(8, 'सरकारी') - 0.2, B, 27900, 0.75, -0.1); tag('जाँच: 1872-73', B, 24900, 700, W(8, 'बैठी') + 0.1, HILITE, 4600)
    n = pr('nyt', B, 34900, 6600, W(8, 'सरकारी') - 0.3, -0.8, 'अख़बार, फ़रवरी 1873', GREY, paper=True)
    shot(W(8, 'वकील'), B, 35000, 0.54, 0.4); add(ring(B - 60, 34900 - 0.375 * n.hh, 3300, 560, W(8, 'परिवार') - 0.05)); shot(W(8, 'हत्या'), B, 34900, 0.55, 0.0); shot(W(8, 'है'), B, 34900, 0.56, -0.3)
    tag('हत्या का शक?', B, 35000, 800, W(8, 'हत्या') - 0.05, room=4200)
    spots = W(8, 'दाग')
    add(Sword(A, 34500, 7000, 5200, W(8, 'एक') - 0.35, spots - 0.1, W(9, 'खून'))); note(A + 2100, 36850, W(8, 'एक')); shot(W(8, 'तलवार') + 0.1, A, 34300, 0.6, -0.5)
    add(ring(A + 100, 34500, 2900, 1500, spots)); shot(E(8), A, 34400, 0.64, -0.2)
    # 9. it was not blood
    shot(W(9, 'में'), A, 34400, 0.65, 0.3); w.seal('खून नहीं', A, 32900, 950, -7, W(9, 'खून') + 0.1); shot(E(9) + 0.1, A, 34200, 0.62, 0.7)
    # 10. under the deck
    burst = W(11, 'धमाके')
    add(Hold(A, 43000, 7000, 9200, L(10) - 0.35, W(10, '9'), W(11, 'भाप') - 0.5, burst)); note(A + 1650, 47280, L(10))
    shot(L(10) + 0.55, A, 42600, 0.56, -0.4, strength=0.05); shot(W(10, 'नीचे') + 0.1, A, 43300, 0.67, 0.2, strength=0.05)
    add(Counter(A, 40300, 1500, 1701, W(10, '1701') - 0.05, dur=1.2, caption='बैरल अल्कोहल', t_out=L(11) - 0.8)); shot(W(10, '1701') + 0.3, A, 42800, 0.62, 0.0, strength=0.05)
    shot(W(10, 'अल्कोहल') + 0.3, A, 42900, 0.63, 0.1, strength=0.05); tag('9 खाली!', A, 42900, 850, W(10, 'खाली') - 0.05, room=3400, t_out=W(11, 'अल्कोहल') - 0.3); shot(W(10, 'खाली'), A, 43500, 0.74, -0.4, strength=0.05); shot(E(10) + 0.1, A, 43500, 0.77, -0.6, strength=0.05)
    # 11. the fear, then the boat
    tag('एक थ्योरी', A, 39100, 640, W(11, 'थ्योरी') - 0.05, HILITE, 3600); shot(W(11, 'कहती'), A, 42300, 0.6, 0.3, strength=0.05); shot(W(11, 'भाप') + 0.1, A, 42000, 0.68, 0.1, strength=0.05)
    shot(burst - 0.05, A - 200, 41700, 0.74, -0.5, strength=0.05); w.film.cue('boom', burst + 0.05, 0.9); w.film.shake(burst + 0.05, 24, 0.5); tag('धमाके का डर', A, 42900, 800, burst - 0.02, room=4200); shot(W(11, 'लगा'), A - 200, 41900, 0.72, -0.3, strength=0.05)
    gone = W(13, 'कभी')
    add(Sea(B, 43000, 7000, 9000, W(11, 'लगा') - 0.1, leave=W(11, 'सब') - 0.2, gone=gone, rot=-0.5)); note(B + 1700, 41500, W(11, 'लगा'))
    shot(W(11, 'सब') + 0.1, B, 43000, 0.6, 0.4, strength=0.05); shot(W(11, 'नाव') + 0.1, B - 200, 44200, 0.74, -0.3, strength=0.05); shot(E(11) + 0.05, B - 250, 44350, 0.78, -0.5, strength=0.05)
    # 12. the model
    add(Blast(A, 53200, 7000, 7600, L(12) - 0.35, W(12, 'धमाका'))); note(A + 1750, 52600, L(12))
    shot(L(12) + 0.55, A, 52700, 0.6, 0.3, strength=0.05); tag('2006', A, 50750, 1050, W(12, '2006') - 0.05, HILITE, 3400, t_out=W(12, 'धमाका') - 0.1); tag('गैस + काग़ज़ के डिब्बे', A, 51900, 520, W(12, 'मॉडल') - 0.05, GREY, 4000, t_out=W(12, 'धमाका') - 0.1); shot(W(12, 'मॉडल') + 0.1, A, 53400, 0.72, -0.3, strength=0.05)
    w.film.cue('boom', W(12, 'धमाका') + 0.05, 0.9); w.film.shake(W(12, 'धमाका') + 0.05, 22, 0.5); shot(W(12, 'उठी'), A, 53000, 0.62, 0.2, strength=0.05)
    tag('जलने का निशान: 0', A, 51200, 800, W(12, 'निशान') - 0.1, HILITE, 4300); shot(W(12, 'निशान'), A, 53400, 0.68, 0.4, strength=0.05); shot(E(12) + 0.05, A, 53500, 0.72, 0.6, strength=0.05)
    # 13. not proved, not found
    w.seal('साबित नहीं हुआ', A, 53700, 900, -7, W(13, 'साबित') - 0.05); shot(W(13, 'साबित'), A, 53400, 0.62, -0.4, strength=0.05); shot(W(13, 'हुआ') + 0.1, A, 53400, 0.6, -0.6, strength=0.05)
    shot(W(13, '10'), B, 44100, 0.68, 0.4, strength=0.05); shot(gone + 0.1, B - 200, 44300, 0.74, 0.0, radius=2600, strength=0.35); shot(E(13) + 0.1, B - 200, 44300, 0.78, -0.3, radius=2300, strength=0.5)
    # 14. the whole wall
    for p, q, t in (((A + 4000, -900), (B - 4200, -900), L(2)), ((B - 3800, 3700), (A + 1500, 5600), L(3)), ((A + 3400, 9500), (B - 3800, 9000), L(4)), ((B - 3600, 12000), (A + 3300, 15600), L(5)),
                    ((A + 3500, 19500), (B - 3300, 18800), L(6)), ((B - 3300, 22000), (A + 3600, 24200), L(7)), ((A + 4200, 28500), (B - 2700, 28500), L(8)), ((B - 3200, 34600), (A + 3400, 34600), L(9)),
                    ((A - 200, 37100), (A - 200, 38600), L(10)), ((A + 3400, 43000), (B - 3400, 43000), W(11, 'सब')), ((B - 3300, 47200), (A + 3400, 50200), L(12))):
        w.string(p, q, t - 0.4)
    return w.ending(E(13) + 0.75, 150, 25500, 0.125, '10 लोग, आज तक लापता', W(14, 'आपको') + 0.1, 'धमाके का डर... या कुछ और?', W(14, 'धमाके') - 0.1)
