"""Tunguska, 1908: a forest lying flat, no crater, and a few bare trees still standing that gave the answer away."""
from kit import *  # noqa: F401,F403


def conifer():
    """One Siberian conifer, foot at (0, 0), 1000 units tall."""
    p = skia.Path(); p.addRect(skia.Rect.MakeLTRB(-16, -260, 16, 0))
    for top, low, half in ((-1000, -640, 120), (-800, -400, 175), (-580, -160, 225)):
        p.moveTo(0, top); p.lineTo(half, low); p.lineTo(-half, low); p.close()
    p.setFillType(skia.PathFillType.kWinding)
    return p


def pole():
    """A tree with its branches blown off."""
    p = skia.Path(); p.moveTo(-20, 0); p.lineTo(-7, -1000); p.lineTo(7, -1000); p.lineTo(20, 0); p.close()
    for y, d in ((-420, 70), (-610, -60), (-760, 45)):
        p.addRect(skia.Rect.MakeLTRB(min(0, d), y - 7, max(0, d), y + 7))
    return p


TREE, POLE = conifer(), pole()


def sky(c, W, H, top, low, a=1, until=0.25):
    p = skia.Paint(); p.setAlphaf(a)
    p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, H * until)], [skia.Color(*top), skia.Color(*low)]))
    c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), p)


def plant(c, path, x, y, tall, turn, col, a=1, rim=None):
    c.save(); c.translate(x, y); c.rotate(turn); c.scale(tall / 1000, tall / 1000); c.drawPath(path, paint(col, a))
    if rim:
        c.drawPath(path, paint(rim, 0.5 * a, stroke=10))
    c.restore()


def glow(c, x, y, r, a, hot=True):
    """A burst of light: wide orange, then yellow, then white."""
    for k, col, s in ((1.0, (255, 120, 40), 0.55), (0.6, (255, 196, 96), 0.8), (0.3, (255, 250, 232), 1)) if hot else ((1.0, (255, 244, 214), 0.5), (0.5, (255, 255, 250), 0.9)):
        c.drawCircle(x, y, r * k, paint(col, min(1, a) * s, blur=r * k * 0.28))


class Morning(Panel):
    """The clear morning over the taiga: a streak, a burst high in the air, and the forest going down away from it."""
    def __init__(self, x, y, w, h, t_in, burst, rot=-0.5):
        super().__init__(x, y, w, h, t_in, rot); self.burst = burst; self.rng = np.random.default_rng(8).random((3, 30, 3))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; k = t - self.burst; bx, by = -W * 0.06, -H * 0.2
        sky(c, W, H, (58, 104, 150), (236, 206, 164), a)
        if k > 0:
            c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), paint((176, 62, 22), 0.5 * min(1, k * 3) * a))
        u = clamp(1 + k / 2.5)
        hx, hy = bx + (1 - u) * W * 0.62, by - (1 - u) * H * 0.3
        if u > 0 and k < 0.5:
            tail = skia.Path(); tail.moveTo(hx + (W * 0.62) * 0.55, hy - H * 0.3 * 0.55); tail.lineTo(hx, hy); f = 1 - ramp(t, self.burst, 0.5)
            c.drawPath(tail, paint((255, 210, 140), 0.6 * f, stroke=230, blur=70)); c.drawPath(tail, paint((255, 252, 240), f, stroke=80, blur=14)); glow(c, hx, hy, 520, f, False)
        if k > 0:
            glow(c, bx, by, 900 + 2300 * ease_out_cubic(ramp(t, self.burst, 0.9)) + 60 * math.sin(t * 9), 0.55 + 0.45 * math.exp(-k * 1.5))
            r = 500 + 5200 * k
            c.drawCircle(bx, by, r, paint((255, 246, 224), 0.7 * max(0, 1 - k / 1.3), stroke=130, blur=30))
        for row, (col, base, tall) in enumerate((((74, 92, 92), 0.25, 1050), ((42, 60, 58), 0.335, 1450), ((14, 24, 24), 0.47, 2000))):
            c.drawRect(skia.Rect.MakeLTRB(-W / 2, H * base - 30, W / 2, H / 2), paint(col, a))
            for i, (q, s, v) in enumerate(self.rng[row][:30 - 6 * row]):
                x = (-0.53 + 1.06 * (i + 0.6 * q) / (30 - 6 * row)) * W; away = 1 if x > bx else -1
                late = self.burst + 0.28 + abs(x - bx) / 6500 + 0.1 * v; fall = ease_in_out(ramp(t, late, 0.55)) if t > late else 0
                plant(c, TREE, x, H * base + 40 * q, tall * (0.75 + 0.45 * s), away * (fall * (80 + 7 * v) + 2 * math.sin(t * 2 + i) * (1 - fall)), col, a)
        if k > 0:
            c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), paint((255, 252, 240), 0.95 * math.exp(-k * 6)))


class Porch(Panel):
    """S. B. Semyonov outside the trading post at Vanavara: the sky opens, heat comes, then the bang throws him down."""
    def __init__(self, x, y, w, h, t_in, split, heat, bang, rot=0.6):
        super().__init__(x, y, w, h, t_in, rot); self.split, self.heat, self.bang = split, heat, bang; self.rng = np.random.default_rng(4).random((26, 2))

    def man(self, c, sit, hot, a):
        """Seated (sit=1) or stretched out (sit=0), facing right; the shirt glows with the heat."""
        skin, dark = (196, 150, 116), (34, 30, 30)
        shirt = tuple(int(p + (q - p) * hot) for p, q in zip((214, 206, 188), (255, 120, 44)))
        if hot > 0:
            c.drawCircle(0, -520, 620, paint((255, 130, 50), 0.5 * hot * a, blur=170))
        knee = (330 * sit + 20, -250 * sit + 60 * (1 - sit)); foot = (350 * sit + 20, 250 * sit + 420 * (1 - sit))
        for d in (0, 40):
            c.drawLine(0, -210 * sit - 60, knee[0] + d, knee[1], paint(dark, a, stroke=130)); c.drawLine(knee[0] + d, knee[1], foot[0] + d, foot[1], paint(dark, a, stroke=110))
            c.drawLine(foot[0] + d, foot[1], foot[0] + d + 110, foot[1], paint((20, 16, 14), a, stroke=90))
        c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(-150, -860, 150, -180), 120, 120), paint(shirt, a))
        c.drawLine(40, -740, 260, -520, paint(shirt, a, stroke=110)); c.drawLine(260, -520, 380, -660 + 160 * sit, paint(skin, a, stroke=70))
        c.drawCircle(20, -1000, 150, paint(skin, a)); c.drawArc(skia.Rect.MakeLTRB(-145, -1165, 185, -835), 175, 190, True, paint(dark, a))
        beard = skia.Path(); beard.moveTo(40, -960); beard.lineTo(168, -960); beard.lineTo(110, -800); beard.close(); c.drawPath(beard, paint((70, 50, 36), a))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; ground = H * 0.3; horizon = H * 0.14
        sky(c, W, H, (70, 116, 158), (224, 214, 188), a, 0.15)
        o, hot = ease_out_cubic(ramp(t, self.split, 0.8)), ramp(t, self.heat, 0.7); k = t - self.bang
        if o > 0:
            c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), paint((150, 40, 14), (0.30 * o + 0.35 * hot) * a))
            left, right = [], []
            for i in range(13):
                f = i / 12; x = W * (0.2 + 0.05 * math.sin(i * 2.3) - 0.02 * i / 12); wide = (90 + 620 * (1 - f) ** 1.2) * o * (1 + 0.06 * math.sin(t * 11 + i))
                left.append((x - wide * (1 + 0.3 * math.sin(i * 5.1)), -H / 2 + (horizon + H / 2) * f)); right.append((x + wide * (1 + 0.3 * math.cos(i * 4.3)), -H / 2 + (horizon + H / 2) * f))
            rift = skia.Path(); rift.moveTo(*left[0]); [rift.lineTo(*q) for q in left[1:] + right[::-1]]; rift.close()
            c.drawPath(rift, paint((255, 110, 30), 0.9 * a, stroke=520, blur=170)); c.drawPath(rift, paint((255, 190, 80), a, blur=40)); c.drawPath(rift, paint((255, 250, 226), 0.95 * a, blur=90))
        for i, (q, s) in enumerate(self.rng):
            plant(c, TREE, (-0.52 + 1.04 * (i + q) / 26) * W, horizon + 60, 620 + 420 * s, 1.5 * math.sin(t * 2 + i) - 9 * max(0, min(1, k * 4)) * math.exp(-max(0, k)), (30, 44, 42), a)
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, horizon, W / 2, H / 2), paint((92, 92, 58), a)); c.drawRect(skia.Rect.MakeLTRB(-W / 2, ground + 220, W / 2, H / 2), paint((70, 66, 44), a))
        wood, line = (104, 74, 48), (62, 42, 28)                         # the trading post, on the left
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, ground - 2500, -W * 0.2, ground + 120), paint(wood, a))
        for i in range(12):
            c.drawLine(-W / 2, ground - 2500 + 218 * i, -W * 0.2, ground - 2500 + 218 * i, paint(line, a, stroke=26))
        roof = skia.Path(); roof.moveTo(-W / 2 - 50, ground - 3900); roof.lineTo(-W * 0.11, ground - 2420); roof.lineTo(-W / 2 - 50, ground - 2420); roof.close(); c.drawPath(roof, paint((54, 40, 32), a))
        pane = skia.Rect.MakeLTRB(-W * 0.43, ground - 1900, -W * 0.3, ground - 1050)
        c.drawRect(pane, paint((250, 190, 110) if o > 0 else (150, 180, 190), a)); c.drawRect(pane, paint((230, 222, 200), a, stroke=60)); c.drawLine(-W * 0.365, ground - 1900, -W * 0.365, ground - 1050, paint((230, 222, 200), a, stroke=40))
        if k > 0.05:
            c.save(); c.clipRect(pane)
            for i in range(9):
                an = i * 0.7; c.drawLine(pane.centerX() + 60, pane.centerY() - 90, pane.centerX() + 60 + math.cos(an) * 900, pane.centerY() - 90 + math.sin(an) * 900, paint((20, 18, 18), a, stroke=20))
            c.restore()
        c.drawRect(skia.Rect.MakeLTRB(-W * 0.2, ground + 40, W * 0.02, ground + 200), paint(wood, a))
        u = ease_out_cubic(ramp(t, self.bang, 0.75)) if k > 0 else 0
        c.save(); c.translate(-W * 0.09 - W * 0.17 * u, ground - 170 - 1500 * math.sin(math.pi * u) * (1 - 0.3 * u) + 560 * u); c.rotate(-92 * u); self.man(c, 1 - u, hot * (1 - 0.6 * u), a); c.restore()
        if u < 1:
            c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(-W * 0.09 - 210, ground - 260, -W * 0.09 + 210, ground + 60), 30, 30), paint((76, 52, 34), a))
        if k > 0:
            c.drawRect(skia.Rect.MakeXYWH(-W / 2, -H / 2, W, H), paint((255, 250, 232), 0.95 * math.exp(-k * 5)))


class FromAbove(Panel):
    """The forest seen from above: every trunk ends up pointing away from the middle, and the middle stays standing."""
    back = (30, 52, 40)

    def __init__(self, x, y, w, h, t_in, wave, rot=0.5):
        super().__init__(x, y, w, h, t_in, rot); self.wave = wave; rng = np.random.default_rng(12)
        self.trees = [(px * w * 0.52, py * h * 0.52, 150 + 130 * s, 0.22 * (v - 0.5)) for px, py, s, v in zip(rng.uniform(-1, 1, 1500), rng.uniform(-1, 1, 1500), rng.random(1500), rng.random(1500))]

    def inside(self, c, res, t, a):
        front = 420 + 7200 * ease_out_cubic(ramp(t, self.wave, 1.3)) if t > self.wave else 0
        c.drawCircle(0, 0, max(1, front), paint((118, 100, 66), 0.75 * a, blur=120))
        up, down, shade = skia.Path(), skia.Path(), skia.Path()
        for x, y, n, v in self.trees:
            d = math.hypot(x, y)
            if d > front or d < 620:
                up.addCircle(x, y, n * (0.2 if d < 620 and front else 0.42))
            else:
                an = math.atan2(y, x) + v; ex, ey = x + math.cos(an) * n * 2.1, y + math.sin(an) * n * 2.1
                down.moveTo(x, y); down.lineTo(ex, ey); shade.moveTo(x + 30, y + 40); shade.lineTo(ex + 30, ey + 40)
        c.drawPath(shade, paint((20, 18, 12), 0.6 * a, stroke=46)); c.drawPath(down, paint((206, 184, 142), a, stroke=36)); c.drawPath(up, paint((20, 78, 50) if not front else (48, 84, 58), a))
        if front:
            f = 1 - ramp(t, self.wave, 1.3); c.drawCircle(0, 0, front, paint((255, 244, 214), 0.8 * f * a, stroke=150, blur=40)); glow(c, 0, 0, 1500, f * a)


class BrightNight(Panel):
    """Midnight in a European city with a sky bright enough to read by."""
    def __init__(self, x, y, w, h, t_in, rot=-0.5):
        super().__init__(x, y, w, h, t_in, rot)

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; base = H * 0.22
        sky(c, W, H, (70, 74, 128), (255, 186, 104), a)
        for i in range(5):
            y = -H * 0.36 + i * H * 0.115; s = math.sin(t * 0.6 + i * 1.7)
            c.drawOval(skia.Rect.MakeXYWH(-W * 0.55 + 500 * s, y, W * 1.1, 210 + 60 * s), paint(((255, 226, 170), (255, 160, 120), (250, 236, 200))[i % 3], 0.42 * a, blur=120))
        far, near = paint((92, 66, 84), a), paint((38, 30, 44), a)
        for i in range(15):
            h = 500 + 420 * abs(math.sin(i * 2.7)); x = -W / 2 + i * W / 14.5; c.drawRect(skia.Rect.MakeLTRB(x, base - h, x + W / 14, base + 50), far)
        c.drawArc(skia.Rect.MakeLTRB(900, base - 1750, 2100, base - 550), 180, 180, True, far); c.drawRect(skia.Rect.MakeLTRB(850, base - 1180, 2150, base), far); c.drawRect(skia.Rect.MakeLTRB(1450, base - 2150, 1550, base - 1700), far)
        tx = -W * 0.27                                                    # a clock tower at twelve
        c.drawRect(skia.Rect.MakeLTRB(tx - 330, base - 2750, tx + 330, base + 50), near); roof = skia.Path(); roof.moveTo(tx - 390, base - 2740); roof.lineTo(tx, base - 3750); roof.lineTo(tx + 390, base - 2740); roof.close(); c.drawPath(roof, near)
        c.drawCircle(tx, base - 2350, 250, paint((255, 240, 200), a)); c.drawLine(tx, base - 2350, tx, base - 2550, paint((30, 24, 30), a, stroke=34)); c.drawLine(tx, base - 2350, tx + 6, base - 2490, paint((30, 24, 30), a, stroke=54))
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, base, W / 2, H / 2), paint((64, 50, 58), a)); c.drawRect(skia.Rect.MakeLTRB(-W / 2, base, W / 2, base + 60), paint((214, 150, 104), 0.6 * a))
        m, rim = paint((22, 18, 26), a), paint((255, 206, 140), 0.8 * a, stroke=22); x, y = 620, H * 0.41
        for s in (-85, 85):
            c.drawLine(x + s, y - 850, x + s, y, paint((22, 18, 26), a, stroke=140))
        coat = skia.Path(); coat.moveTo(x - 210, y - 1650); coat.lineTo(x + 210, y - 1650); coat.lineTo(x + 300, y - 620); coat.lineTo(x - 300, y - 620); coat.close(); c.drawPath(coat, m); c.drawPath(coat, rim)
        c.drawCircle(x, y - 1830, 165, m); c.drawCircle(x, y - 1830, 165, rim); c.drawRect(skia.Rect.MakeLTRB(x - 260, y - 1950, x + 260, y - 1900), m); c.drawRRect(skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(x - 160, y - 2130, x + 160, y - 1910), 60, 60), m)
        sway = 14 * math.sin(t * 2.2)
        for s in (-1, 1):                                                 # the open newspaper: grey rows, no invented words
            page = skia.Path(); page.moveTo(x, y - 1480 + sway); page.lineTo(x + s * 560, y - 1560 + sway); page.lineTo(x + s * 560, y - 860 + sway); page.lineTo(x, y - 780 + sway); page.close(); c.drawPath(page, paint((250, 238, 210) if s > 0 else (232, 218, 190), a))
            for i in range(7):
                yy = y - 1390 + sway + 84 * i; c.drawLine(x + s * 60, yy - 10, x + s * 500, yy - 72, paint((120, 104, 92), a, stroke=42 if i == 0 else 20))
        c.drawLine(x, y - 1480 + sway, x, y - 780 + sway, paint((150, 132, 112), a, stroke=16))


class Airburst(Panel):
    """The ground cut from the side: a burst overhead pushes straight down on the middle and sideways on the rest."""
    def __init__(self, x, y, w, h, t_in, bursts, scale_t, rot=-0.4):
        super().__init__(x, y, w, h, t_in, rot); self.bursts, self.scale_t = bursts, scale_t; self.rng = np.random.default_rng(6).random((40, 2))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; ground, by = H * 0.33, -H * 0.27
        sky(c, W, H, (26, 40, 66), (150, 150, 140), a, 0.33)
        last = self.bursts[-1]; fired = [b for b in self.bursts if t >= b and not (b < last and t > last - 0.9)]
        if t > last - 0.7 and t < last:                                   # the stone on its way in
            u = ramp(t, last - 0.7, 0.7); hx, hy = W * 0.6 * (1 - u), by - H * 0.28 * (1 - u)
            c.drawLine(hx + 1900, hy - 1250, hx, hy, paint((255, 190, 110), 0.7 * a, stroke=240, blur=70)); glow(c, hx, hy, 560, a, False); c.drawCircle(hx, hy, 150, paint((70, 52, 44), a))
        for b in fired:
            k = t - b; glow(c, 0, by, 700 + 900 * ease_out_cubic(min(1, k * 1.6)) + 40 * math.sin(t * 8), (0.5 + 0.5 * math.exp(-k * 1.4)) * a)
            for i in range(4):
                r = (k - 0.16 * i) * 4300
                if 300 < r < 6800:
                    f = max(0, 1 - r / 6800); c.drawArc(skia.Rect.MakeLTRB(-r, by - r, r, by + r), 20, 140, False, paint((255, 240, 206), 0.85 * f * a, stroke=70, blur=8))
        if fired:
            for x in (-420, 0, 420):                                      # straight down in the middle
                y1 = ground - 1750; y0 = by + 1500; u = ease_out_cubic(ramp(t, fired[0] + 0.5, 0.5)); y2 = y0 + (y1 - y0) * u
                if u > 0:
                    c.drawLine(x, y0, x, y2, paint(HILITE, a, stroke=80)); tip = skia.Path(); tip.moveTo(x - 150, y2 - 60); tip.lineTo(x + 150, y2 - 60); tip.lineTo(x, y2 + 190); tip.close(); c.drawPath(tip, paint(HILITE, a))
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, ground, W / 2, H / 2), paint((58, 46, 36), a)); c.drawRect(skia.Rect.MakeLTRB(-W / 2, ground, W / 2, ground + 110), paint((104, 92, 56), a))
        for i, (q, s) in enumerate(self.rng):
            x = (-0.52 + 1.04 * (i + 0.5 * q) / 40) * W
            if abs(x) < W * 0.125:
                shake = sum(5 * math.sin(t * 30 + i) * math.exp(-3 * (t - b)) for b in fired); plant(c, POLE, x, ground + 30, 1350 + 260 * s, shake, (232, 220, 196), a)
            else:
                plant(c, POLE, x, ground - 20 - 130 * q, 1000 + 300 * s, (84 + 8 * s) * (1 if x > 0 else -1), (122, 98, 72), a, (40, 30, 22))
        u = ease_out_cubic(ramp(t, self.scale_t, 0.5))
        if u > 0:                                                         # how high
            x = W * 0.36; top = ground - (ground - by) * u; c.drawLine(x, ground, x, top, paint(CREAM, a, stroke=46))
            for y in (ground, top):
                c.drawLine(x - 190, y, x + 190, y, paint(CREAM, a, stroke=46))


class Yield(Panel):
    """One dot for the Hiroshima bomb, then two hundred of them."""
    back = (24, 22, 26)

    def __init__(self, x, y, w, h, t_in, one, many, rot=0.5):
        super().__init__(x, y, w, h, t_in, rot); self.one, self.many = one, many

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; u = ramp(t, self.many, 0.9)
        for n in range(200):
            x, y = (n % 20 - 9.5) * W / 21, H * 0.27 - (n // 20) * W / 21
            if n == 110 and t > self.one:
                p = ramp(t, self.one, 0.25); c.drawCircle(x, y, 330 * p, paint((255, 90, 40), 0.6 * a * p, blur=90)); c.drawCircle(x, y, 118 * p, paint((255, 214, 96), a * p))
            elif n != 110 and abs(n - 110) / 110 < u:
                c.drawCircle(x, y, 118, paint((226, 60, 34), a))


class Comet(Panel):
    """A comet with its tail, crossing a field of stars."""
    back = (8, 12, 28)

    def __init__(self, x, y, w, h, t_in, rot=-0.5):
        super().__init__(x, y, w, h, t_in, rot); self.stars = np.random.default_rng(31).random((110, 3))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        for x, y, s in self.stars:
            c.drawCircle((x - 0.5) * W, (y - 0.5) * H, 8 + 14 * s, paint((226, 234, 250), (0.3 + 0.6 * s) * a * (0.75 + 0.25 * math.sin(t * 3 + 40 * s))))
        u = (t - self.t_in) * 0.07; hx, hy = W * (-0.1 - 0.5 * u), H * (0.06 + 0.3 * u)
        for spread, reach, col, s in ((620, 5200, (96, 150, 230), 0.5), (330, 4700, (190, 220, 255), 0.55), (120, 3800, (255, 255, 255), 0.7)):
            tail = skia.Path(); tail.moveTo(hx - 120, hy + 60); tail.lineTo(hx + reach - spread * 0.4, hy - reach * 0.42 - spread); tail.lineTo(hx + reach + spread * 0.4, hy - reach * 0.42 + spread); tail.close(); c.drawPath(tail, paint(col, s * a, blur=110))
        c.drawCircle(hx, hy, 620, paint((170, 210, 255), 0.7 * a, blur=150)); c.drawCircle(hx, hy, 250, paint((250, 253, 255), a, blur=20))


class Spread(Item):
    """Light spreading west over the map from the blast."""
    z = 24

    def __init__(self, a, b, t_in, dur):
        super().__init__(t_in, sfx=False); self.a, self.b, self.dur = a, b, dur

    def draw(self, c, res, t):
        u = ease_in_out(ramp(t, self.t_in, self.dur)); (x0, y0), (x1, y1) = self.a, self.b; x = x0 + (x1 - x0) * u; y = y0 + (y1 - y0) * u
        c.drawLine(x0, y0, x, y, paint((255, 214, 110), 0.5, stroke=1500, blur=330)); c.drawLine(x0, y0, x, y, paint((255, 240, 190), 0.45, stroke=600, blur=170))


def build_film(doc):
    w = Wall(doc); W, L, E, shot, tag, pr, add = w.W, w.L, w.E, w.shot, w.tag, w.pr, w.add
    A, B = -4700, 4900; boom = lambda t: (w.film.cue('boom', t, 0.95), w.film.shake(t, 24, 0.5))
    note = lambda x, y, t: tag('चित्रण', x, y, 330, t, room=1300, hit=0.0)
    # 1. the sky, the trees, and no crater
    burst = W(1, 'फट'); trees8 = W(1, '8')
    add(Morning(A, 0, 7000, 9000, -1, burst)); note(A + 2250, 4150, -1); boom(burst + 0.03)
    shot(0, A + 200, -500, 0.72, 0.9, strength=0.05); shot(burst, A - 200, -500, 0.62, -0.2, strength=0.05); shot(trees8 - 0.15, A, 200, 0.6, -0.5, strength=0.05)
    pr('trees', B, 0, 8300, trees8 - 0.5, 0.6, 'असली तस्वीर, 1929', GREY); shot(trees8 + 0.45, B, 700, 0.66, 0.3); shot(W(1, 'लेकिन'), B, 850, 0.63, -0.3)
    tag('करीब 8 करोड़ पेड़', B, -1900, 800, trees8 + 0.25, HILITE, 5200, t_out=L(2)); w.seal('गड्ढा: 0', B, 1100, 1150, -7, W(1, 'गड्ढा') + 0.05, t_out=L(2) + 0.2); shot(E(1), B, 900, 0.6, -0.7)
    # 2. when and where
    sib = w.geo('sib', A, 9300, 9600); tx, ty = sib.place('Tunguska'); june, russia = W(2, '30'), W(2, 'टुंगुस्का')
    shot(june - 0.05, A, 8900, 0.46, 0.4, strength=0.1); tag('30 जून 1908', A, 6150, 1150, june, HILITE, 5200); add(RegionFill(sib, ['Russia'], (92, 116, 104), W(2, 'रूस') - 0.1))
    add(XMarker(tx, ty, None, t_in=russia - 0.1, size=3.2)); tag('टुंगुस्का', tx, ty + 1050, 640, russia - 0.05, room=2600); add(ring(tx, ty, 900, 850, russia + 0.25, HILITE)); shot(russia + 0.15, tx, ty + 100, 0.66, -0.4, strength=0.1); shot(russia + 0.95, tx, ty + 100, 0.69, -0.5, strength=0.1)
    pr('news', A, 17200, 5400, W(2, 'सुबह') - 0.45, 0.9, 'साइबेरिया का अख़बार, 1908', GREY, paper=True); shot(W(2, 'सुबह') + 0.65, A, 18650, 0.68, 0.5); tag('सुबह, करीब 7:15', A, 16300, 640, W(2, '7') - 0.1, HILITE, 4300); shot(E(2) + 0.05, A, 18700, 0.7, 0.2)
    # 3-4. the man on the porch
    split, bang = W(3, 'आसमान'), W(4, 'धमाका')
    add(Porch(B, 9000, 7200, 9200, L(3) - 0.4, split, W(4, 'गर्मी') - 0.1, bang)); note(B + 1050, 13250, L(3))
    shot(L(3) + 0.5, B, 8800, 0.6, 0.4, strength=0.05); tag('65 km दूर', B, 5900, 850, W(3, '65'), HILITE, 4200, t_out=split - 0.3); shot(W(3, 'आदमी') + 0.2, B - 500, 10700, 0.95, -0.3, strength=0.05)
    shot(split + 0.35, B + 300, 8300, 0.62, 0.3, strength=0.05); shot(W(3, 'हिस्सों'), B + 400, 7900, 0.68, 0.5, strength=0.05)
    shot(W(4, 'गर्मी') + 0.1, B - 500, 10500, 0.86, -0.4, strength=0.05); shot(bang - 0.15, B - 500, 10600, 0.95, -0.6, strength=0.05); boom(bang + 0.03); shot(bang + 0.35, B - 700, 10300, 0.68, 0.5, strength=0.05); shot(E(4) + 0.3, B - 900, 10900, 0.78, 0.2, strength=0.05)
    # 5. how much forest
    km = W(5, '2150')
    add(FromAbove(A, 25600, 7600, 8600, L(5) - 0.6, km - 0.1)); note(A + 2400, 29600, L(5)); w.film.cue('boom', km, 0.6)
    shot(L(5) + 0.1, A, 25300, 0.72, -0.6, strength=0.05); shot(km + 0.9, A, 25500, 0.54, 0.5, strength=0.05); tag('2150 वर्ग km', A, 23100, 950, km, HILITE, 5400); shot(W(5, 'बिछ'), A, 25500, 0.56, 0.7, strength=0.05)
    tag('दिल्ली से भी बड़ा', A, 28600, 800, W(5, 'दिल्ली') - 0.05, room=5400); shot(W(5, 'दिल्ली') + 0.1, A, 25900, 0.6, 0.2, strength=0.05); shot(E(5) + 0.05, A, 25900, 0.62, 0.0, strength=0.05)
    # 6. nights without darkness
    eur = w.geo('eur', B, 17200, 9000); t0, t1 = eur.place('Tunguska'), eur.place('London'); far = W(6, 'हज़ारों')
    shot(L(6) + 0.45, t0[0] - 900, t0[1] + 100, 0.8, 0.5, strength=0.1); shot(far - 0.1, t0[0] - 900, t0[1] + 100, 0.85, 0.3, strength=0.1); add(XMarker(*t0, None, t_in=L(6) + 0.2, size=2.4)); add(Spread(t0, t1, far, 1.6)); shot(W(6, 'यूरोप') + 0.1, t1[0] + 1500, t1[1] - 100, 0.8, -0.4, strength=0.1); shot(W(6, 'यूरोप') + 0.6, t1[0] + 1500, t1[1] - 100, 0.83, -0.5, strength=0.1)
    add(XMarker(*t1, None, t_in=W(6, 'यूरोप') - 0.1, size=2.4)); tag('यूरोप', t1[0] + 1100, t1[1] - 1000, 620, W(6, 'यूरोप') - 0.05, HILITE, 2200)
    add(BrightNight(B, 23900, 7200, 8600, W(6, 'रात') - 0.5)); note(B + 1900, 27850, W(6, 'रात')); shot(W(6, 'रात') + 0.5, B - 300, 22900, 0.62, 0.4, strength=0.05); shot(W(6, 'लोग') - 0.1, B, 23200, 0.64, 0.2, strength=0.05)
    tag('आधी रात', B, 20900, 850, W(6, 'आधी') - 0.05, HILITE, 4200); shot(W(6, 'अख़बार'), B + 500, 25700, 0.95, -0.4, strength=0.05); shot(E(6) + 0.05, B + 500, 25700, 1.0, -0.6, strength=0.05)
    # 7. nineteen years
    y = 34600; k = pr('kulik', A, y, 5400, L(7) - 0.1, -0.9); years = W(7, '19')
    shot(L(7) + 0.5, A, y - 300, 0.6, 0.4); tag('19 साल बाद', A, y - 2450, 950, years - 0.05, t_out=W(7, '1927') - 0.35); shot(years + 0.2, A, y + 100, 0.66, 0.1)
    tag('1927', A, y - 2450, 1000, W(7, '1927') - 0.05, HILITE, 3600); tag('लियोनिद कुलिक', A, y + 2150, 760, W(7, 'लियोनिद') - 0.05, room=4800); shot(W(7, 'लियोनिद'), A, y + 300, 0.72, -0.4); shot(E(7) + 0.05, A, y + 350, 0.75, -0.7)
    # 8. the crater that was not there
    pr('sketch', B, 34200, 5000, L(8) - 0.4, 0.8, 'उस इलाक़े का नक्शा, 1931', GREY); shot(L(8) + 0.5, B, 33600, 0.6, -0.3); tag('गड्ढा?', B, 33000, 1000, W(8, 'गड्ढा') - 0.05, HILITE, 3600); shot(W(8, 'ढूँढने'), B, 33700, 0.68, 0.3)
    pr('trees2', A, 43000, 7600, W(8, 'लेकिन') - 0.4, -0.7, 'कुलिक की टीम की तस्वीर', GREY); shot(W(8, 'मिला') + 0.15, A, 43800, 0.64, 0.4); tag('सिर्फ़ गिरा हुआ जंगल', A, 41000, 700, W(8, 'सिर्फ़'), room=5400); shot(E(8) + 0.05, A, 43850, 0.67, 0.1)
    # 9-10. the trees that stayed up
    air, high = W(10, 'हवा'), W(10, '5'); again = W(11, 'फट')
    add(Airburst(B, 43800, 7600, 9400, L(9) - 0.35, (air, again), high - 0.1)); note(B + 1650, 48150, L(9)); G = 43800 + 9400 * 0.33
    shot(L(9) + 0.45, B, 44300, 0.56, 0.3, strength=0.05); shot(W(9, 'खड़े') + 0.1, B, G - 600, 0.74, -0.3, strength=0.05); tag('बीच के पेड़ खड़े', B, G - 2050, 620, W(9, 'खड़े') - 0.05, HILITE, 3600, t_out=L(10) - 0.1); shot(E(9) + 0.1, B, G - 600, 0.8, -0.5, strength=0.05)
    shot(W(10, 'ज़मीन'), B, G - 500, 0.74, 0.2, strength=0.05); tag('असली सुराग', B, G - 2050, 700, L(10) + 0.05, room=3800, t_out=air - 0.8); boom(air + 0.03); shot(air + 0.2, B, 43300, 0.56, -0.3, strength=0.05)
    tag('5-10 km ऊपर', B, 40300, 850, high, HILITE, 5200, t_out=W(11, 'पत्थर')); shot(high + 0.3, B, 43600, 0.58, 0.2, strength=0.05); shot(E(10) + 0.05, B, 43600, 0.6, 0.4, strength=0.05)
    # 11. a stone that never landed
    pr('rock', A, 51300, 6800, L(11) - 0.3, 0.7, 'ऐसा ही एक क्षुद्रग्रह: इतोकावा', GREY); shot(L(11) + 0.55, A, 52150, 0.6, -0.5); tag('करीब 50 मीटर', A, 49000, 800, W(11, '50') - 0.05, HILITE, 5000); shot(W(11, 'पत्थर'), A, 52200, 0.66, 0.2)
    shot(W(11, 'ज़मीन') + 0.1, B, 43500, 0.56, 0.5, strength=0.05); boom(again + 0.03); shot(E(11) + 0.1, B, 43100, 0.63, 0.0, strength=0.05)
    # 12. how strong
    hundreds = W(12, 'सैकड़ों')
    add(Yield(A, 60200, 7000, 6600, L(12) - 0.35, W(12, 'हिरोशिमा'), hundreds)); shot(L(12) + 0.45, A, 59900, 0.6, 0.4, strength=0.05); tag('1 हिरोशिमा बम', A + 160, 59550, 560, W(12, 'हिरोशिमा'), HILITE, 3000, t_out=hundreds - 0.5)
    tag('सैकड़ों गुना', A, 57900, 950, hundreds - 0.05, room=5400); shot(hundreds + 0.3, A, 59900, 0.62, -0.1, strength=0.05); shot(E(12) + 0.2, A, 59900, 0.66, -0.4, strength=0.05)
    # 13. nothing in the swamp, and the other idea
    pr('swamp', B, 52700, 7400, L(13) - 0.35, -0.6, 'धमाके की जगह का दलदल', GREY); shot(L(13) + 0.5, B, 53500, 0.64, 0.4); w.seal('पक्का टुकड़ा: 0', B, 52900, 950, -6, W(13, 'नहीं') - 0.05); shot(W(13, 'मिला'), B, 53500, 0.67, -0.2)
    add(Comet(B, 60000, 7400, 6400, W(13, 'वैज्ञानिक') - 0.5)); note(B + 2300, 62850, W(13, 'वैज्ञानिक')); shot(W(13, 'वैज्ञानिक') + 0.15, B, 59600, 0.6, 0.3, strength=0.05); tag('या धूमकेतु?', B, 58000, 800, W(13, 'धूमकेतु') - 0.05, HILITE, 4800); shot(E(13) + 0.1, B, 59700, 0.66, -0.3, strength=0.05)
    # 14. the whole wall
    for p, q, t in (((A + 3600, -400), (B - 4200, -400), trees8), ((B - 3900, 2600), (A + 3000, 6000), june), ((A + 2700, 16800), (B - 3600, 12500), L(3)), ((B - 3600, 12900), (A + 3500, 22500), L(5)),
                    ((A + 3800, 23000), (B - 4400, 18500), far), ((B - 3500, 27000), (A + 2700, 32000), L(7)), ((A + 2700, 34600), (B - 2500, 34200), L(8)), ((B - 2500, 38000), (A + 3600, 41000), W(8, 'लेकिन')),
                    ((A + 3800, 43500), (B - 3800, 43500), L(9)), ((B - 3700, 47800), (A + 3300, 50500), L(11)), ((A, 54400), (A, 56900), L(12)), ((A + 3500, 59500), (B - 3600, 54500), L(13)), ((B, 55100), (B, 56800), W(13, 'वैज्ञानिक'))):
        w.string(p, q, t - 0.4)
    return w.ending(E(13) + 0.75, 150, 29500, 0.112, 'न गड्ढा, न पक्का टुकड़ा', W(14, 'आपको') + 0.1, 'पत्थर... या धूमकेतु?', W(14, 'पत्थर') - 0.1)
