"""Scene helpers for the wide (16:9) parts of this film: a wall laid out in wide cells, and pictures drawn in code.
A cell is one full frame at zoom 0.43; cells run left to right, so the camera travels sideways across the wall."""
from kit import *  # noqa: F401,F403
from kit import Panel, Wall
from engine import CREAM as PAPER

CELL_W, CELL_H = 9600, 5800


class WideWall(Wall):
    """Same calls as kit.Wall. The subject sits a little above the middle: one caption line runs under it."""

    def __init__(self, doc, cols=4, rows=4):
        super().__init__(doc)
        self.cols, self.rows = cols, rows
        self.film.fade_out = 0.35

    def cell(self, col, row):
        return (col - (self.cols - 1) / 2) * CELL_W, (row - (self.rows - 1) / 2) * CELL_H

    def shot(self, t, x, y, zoom, rot=0.0, radius=None, strength=0.2):
        self.film.shot(t, x, y + 110 / zoom, zoom, rot, radius or 2100 / zoom, strength)

    def node(self, text, x, y, size, t, back=CREAM, t_out=None):
        """A name plate for a family tree."""
        return self.add(BigText(text, x, y, size, t, t_out, bar=back, bar_h=1.0, rgb=CREAM if back in (RED, GREY) else INK,
                                shadow=False, grunge=False, z=45, hit=0.25))

    def note(self, p, text, t, size=270):
        """A small caption for a photo, on its upper left corner: the lower edge belongs to the spoken words."""
        wide = text_width(self.res, text, size, 'cond')
        x, y = p.x - p.w / 2 + wide / 2 + 260, p.y - p.hh / 2 + 480
        return self.tag(text, x, y, size, t, GREY, 9000, hit=0.0, z=30)

    def line(self, p, q, t, rgb=(150, 24, 20), dur=0.4):
        self.add(Line(p, q, t, dur, rgb))


class Line(Item):
    """A straight drawn line (family tree, time line)."""
    z = 20

    def __init__(self, p, q, t_in, dur, rgb, width=44):
        super().__init__(t_in, sfx=False)
        self.p, self.q, self.dur, self.rgb, self.width = p, q, dur, rgb, width

    def draw(self, c, res, t):
        u = ease_in_out(ramp(t, self.t_in, self.dur))
        if u > 0:
            x, y = self.p[0] + (self.q[0] - self.p[0]) * u, self.p[1] + (self.q[1] - self.p[1]) * u
            c.drawLine(self.p[0] + 10, self.p[1] + 24, x + 10, y + 24, paint((0, 0, 0), 0.4, stroke=self.width, blur=12))
            c.drawLine(*self.p, x, y, paint(self.rgb, 1, stroke=self.width))


class Thirds(Item):
    """The estate as one bar in three equal shares; `lit` colours the middle one."""
    z = 14

    def __init__(self, x, y, w, h, t_in, lit):
        super().__init__(t_in)
        self.x, self.y, self.w, self.h, self.lit = x, y, w, h, lit

    def cues(self):
        return [('pop', self.t_in, 0.7, {}), ('impact', self.lit, 0.5, {})]

    def draw(self, c, res, t):
        a = ease_out_cubic(ramp(t, self.t_in, 0.35))
        if a <= 0:
            return
        gap, one = self.w * 0.015, self.w / 3
        u = ease_out_cubic(ramp(t, self.lit, 0.35))
        for k in (0, 2, 1):
            grow = 0.1 * u * self.h if k == 1 else 0
            box = skia.Rect.MakeXYWH(self.x - self.w / 2 + k * one + gap, self.y - self.h / 2 - grow, one - 2 * gap, self.h + 2 * grow)
            base = PAPER if k != 1 else tuple(p + (q - p) * u for p, q in zip(PAPER, HILITE))
            c.drawRect(box.makeOffset(24, 55), paint((0, 0, 0), 0.5 * a, blur=40))
            c.drawRect(box, paint(base, a * (1 - 0.35 * u if k != 1 else 1)))
            draw_text(c, res, '1/3', box.centerX(), box.centerY() + self.h * 0.17, self.h * 0.48, 'cond', INK, a * (0.45 if k != 1 else 0.45 + 0.55 * u), 0, 'center')


class Ghat(Panel):
    """Drawn river bank: an ascetic by his fire, boats, and people who walk past, then stop to look (from `stop` on).
    sky: [(second, night 0..1)]. It shows no real person: a face is only a few lines."""

    def __init__(self, x, y, w, h, t_in, sky, walk=None, stop=None, rot=0.4, size=1.0):
        super().__init__(x, y, w, h, t_in, rot)
        self.sky, self.walk, self.stop, self.size = sky, walk, stop, size
        rng = np.random.default_rng(12)
        self.stars, self.trees, self.glints = rng.random((110, 3)), rng.random((60, 3)), rng.random((170, 4))

    def night(self, t):
        return float(np.interp(t, [k[0] for k in self.sky], [k[1] for k in self.sky]))

    def inside(self, c, res, t, a):
        W, H, n = self.w, self.h, self.night(t)
        mixed = lambda day, dark: tuple(p + (q - p) * n for p, q in zip(day, dark))
        far, bank = -0.10 * H, 0.17 * H                                     # horizon; edge of the raised road
        rect = skia.Rect.MakeLTRB
        p = skia.Paint()
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, far)],
                    [skia.Color(*map(int, mixed((112, 140, 160), (9, 14, 32)))), skia.Color(*map(int, mixed((240, 206, 158), (58, 78, 104))))]))
        c.drawRect(rect(-W / 2, -H / 2, W / 2, far + 10), p)
        for x, y, s in self.stars:
            c.drawCircle((x - 0.5) * W, -H / 2 + y * H * 0.36, 7 + 10 * s, paint((235, 240, 250), n * (0.3 + 0.5 * s) * (0.7 + 0.3 * math.sin(t * 3 + s * 40))))
        sun, moon = (-0.30 * W, far - 0.05 * H + 0.2 * H * n), (0.33 * W, -0.36 * H + 0.3 * H * (1 - n))
        c.drawCircle(*sun, 560, paint((255, 214, 150), 0.5 * (1 - n), blur=190)); c.drawCircle(*sun, 210, paint((255, 236, 200), 1 - n))
        c.drawCircle(*moon, 330, paint((214, 224, 236), 0.28 * n, blur=120)); c.drawCircle(*moon, 170, paint((236, 238, 232), n))
        p = skia.Paint()                                                    # the river
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, far), skia.Point(0, bank)],
                    [skia.Color(*map(int, mixed((214, 190, 156), (42, 60, 84)))), skia.Color(*map(int, mixed((96, 112, 116), (14, 24, 38))))]))
        c.drawRect(rect(-W / 2, far, W / 2, bank + 60), p)
        shore = paint(mixed((104, 100, 92), (12, 18, 28)), 1)
        c.drawRect(rect(-W / 2, far - 45, W / 2, far + 12), shore)
        for x, s, v in self.trees:
            c.drawOval(skia.Rect.MakeXYWH((x - 0.5) * W - 160, far - 60 - 150 * s, 220 + 260 * v, 200 + 120 * s), shore)
        for x, w2, h2 in ((-0.16, 620, 230), (0.05, 820, 190), (0.27, 540, 260)):   # river-front houses
            c.drawRect(rect(x * W, far - h2, x * W + w2, far), shore)
            for k in range(int(w2 // 110)):
                c.drawRect(skia.Rect.MakeXYWH(x * W + 40 + k * 110, far - h2 + 60, 40, 70), paint((250, 206, 120), 0.75 * n if (k * 5 + w2) % 3 else 0))
        for x, y, s, v in self.glints:
            gy = far + 25 + (y ** 1.4) * (bank - far - 40); long = 60 + 240 * s * (0.4 + y)
            gx = ((x + 0.004 * t * (1 + v)) % 1 - 0.5) * W
            c.drawLine(gx, gy, gx + long, gy, paint(mixed((255, 236, 204), (130, 160, 190)), (0.18 + 0.22 * v) * (0.6 + 0.4 * math.sin(t * 2.2 + v * 30)), stroke=7 + 9 * y))
        for x0, y, k, v in ((-0.36, 0.02, 1.25, 34), (0.30, -0.035, 0.75, -20), (0.02, -0.06, 0.45, 13)):
            self.boat(c, x0 * W + v * (t - self.t_in), y * H + 9 * math.sin(t * 1.6 + k * 9), k, mixed((58, 50, 44), (6, 10, 16)))
        # the raised road
        c.drawRect(rect(-W / 2, bank, W / 2, H / 2), paint(mixed((146, 128, 106), (34, 32, 34)), 1))
        c.drawRect(rect(-W / 2, bank, W / 2, bank + 95), paint(mixed((196, 178, 150), (58, 56, 58)), 1))
        for k in range(24):
            x = -W / 2 + k * W / 23
            c.drawLine(x, bank + 8, x, bank + 92, paint((20, 16, 12), 0.35, stroke=9))
            c.drawLine(x, bank + 100, x * 1.5, H / 2, paint((20, 16, 12), 0.16, stroke=9))
        for k in (0.3, 0.42):
            c.drawLine(-W / 2, k * H, W / 2, k * H, paint((20, 16, 12), 0.14, stroke=9))
        if self.walk is not None and t > self.walk:
            for k, (start, end, pace) in enumerate(((-0.60, -0.37, 1.0), (-0.70, -0.27, 1.0), (0.66, 0.40, 1.0), (0.78, 0.31, 1.0))):
                u = ease_out_cubic(ramp(t, self.walk, max(0.5, (self.stop or t + 9) - self.walk)))
                x = W * (start + (end - start) * u)
                self.person(c, x, bank + 430 + 60 * (k % 2), 1.0 + 0.07 * (k % 2), t * 7 + k * 2, 0 if u >= 1 else 1, mixed((44, 38, 36), (9, 10, 16)), k)
        fire, seat = (-0.105 * W, 0.355 * H), (0.045 * W, 0.375 * H)
        flick = 0.85 + 0.1 * math.sin(t * 13) + 0.07 * math.sin(t * 23.7)
        self.sadhu(c, *seat, H * 0.62 / 1000, n, flick)
        self.fire(c, *fire, H * 0.62 / 1000, t, flick)
        glow = skia.Paint(); glow.setBlendMode(skia.BlendMode.kPlus)
        glow.setShader(skia.GradientShader.MakeRadial(skia.Point(fire[0], fire[1] - 200), 2700,
                       [skia.Color(255, 140, 40, int(105 * flick * (0.35 + 0.65 * n))), skia.Color(255, 110, 20, int(38 * n)), skia.Color(0, 0, 0, 0)], [0, 0.4, 1]))
        c.drawRect(rect(-W / 2, -H / 2, W / 2, H / 2), glow)

    def boat(self, c, x, y, k, rgb):
        c.save(); c.translate(x, y); c.scale(k, k)
        hull = skia.Path(); hull.moveTo(-620, -120); hull.quadTo(-300, 40, 0, 40); hull.quadTo(330, 40, 700, -190); hull.quadTo(380, 130, 0, 130); hull.quadTo(-380, 130, -620, -120); hull.close()
        hood = skia.Path(); hood.moveTo(-230, 50); hood.quadTo(-230, -150, 20, -150); hood.quadTo(260, -150, 260, 50); hood.close()
        c.drawPath(hull, paint(rgb, 1)); c.drawPath(hood, paint(rgb, 1))
        c.drawCircle(-420, -215, 34, paint(rgb, 1)); c.drawLine(-420, -170, -420, -10, paint(rgb, 1, stroke=62)); c.drawLine(-455, -230, -600, 190, paint(rgb, 1, stroke=13))
        c.drawRect(skia.Rect.MakeLTRB(-420, 135, 420, 190), paint(rgb, 0.3, blur=22)); c.restore()

    def person(self, c, x, y, k, step, moving, rgb, kind):
        """A passer-by, 1000 units tall, seen as a shape only."""
        ink = paint(rgb, 1); s = math.sin(step) * 95 * moving
        c.save(); c.translate(x, y); c.scale(k, k)
        c.drawOval(skia.Rect.MakeXYWH(-190, -25, 380, 60), paint((0, 0, 0), 0.35, blur=20))
        c.drawLine(-20, -420, -45 - s, -10, paint(rgb, 1, stroke=74)); c.drawLine(20, -420, 45 + s, -10, paint(rgb, 1, stroke=74))
        body = skia.Path(); body.moveTo(-105, -835); body.quadTo(0, -880, 105, -835); body.lineTo(150, -300); body.lineTo(-150, -300); body.close()
        c.drawPath(body, ink); c.drawOval(skia.Rect.MakeLTRB(-66, -1030, 66, -865), ink)
        c.drawLine(-105, -800, -150 + s * 0.6, -480, paint(rgb, 1, stroke=56)); c.drawLine(105, -800, 150 - s * 0.6, -480, paint(rgb, 1, stroke=56))
        if kind % 2:
            c.drawOval(skia.Rect.MakeLTRB(-82, -1062, 82, -955), ink)          # turban
        elif kind == 0:
            c.drawLine(150 - s * 0.6, -480, 190, -20, paint(rgb, 1, stroke=17))  # walking stick
        c.restore()

    def sadhu(self, c, x, y, k, n, flick):
        skin, cloth, hair = [tuple(v * (1 - 0.52 * n) for v in q) for q in ((150, 142, 134), (150, 84, 44), (66, 54, 46))]
        lit = paint((255, 168, 84), (0.35 + 0.55 * n) * flick, stroke=13, blur=4)
        c.save(); c.translate(x, y); c.scale(k, k)
        c.drawOval(skia.Rect.MakeXYWH(-520, -45, 1040, 110), paint((0, 0, 0), 0.5, blur=36))
        for side in (-1, 1):                                                   # hair behind the shoulders
            for j in range(5):
                q = skia.Path(); q.moveTo(side * (30 + 9 * j), -880); q.cubicTo(side * (135 + 14 * j), -800, side * (110 + 20 * j), -650, side * (95 + 22 * j), -575 + 14 * j)
                c.drawPath(q, paint(hair, 1, stroke=42))
        torso = skia.Path(); torso.moveTo(-150, -120); torso.quadTo(-165, -330, -235, -520); torso.quadTo(-235, -625, -80, -655); torso.lineTo(80, -655)
        torso.quadTo(235, -625, 235, -520); torso.quadTo(165, -330, 150, -120); torso.close()
        c.drawPath(torso, paint(skin, 1))
        c.drawRect(skia.Rect.MakeLTRB(-58, -735, 58, -620), paint(skin, 1))
        legs = skia.Path(); legs.moveTo(-470, -40); legs.quadTo(-480, -165, -330, -185); legs.quadTo(-120, -250, 0, -205); legs.quadTo(120, -250, 330, -185)
        legs.quadTo(480, -165, 470, -40); legs.quadTo(300, 40, 0, 22); legs.quadTo(-300, 40, -470, -40); legs.close()
        c.drawPath(legs, paint(cloth, 1))
        for j in (-1, 1):
            fold = skia.Path(); fold.moveTo(j * 420, -90); fold.quadTo(j * 160, -60, -j * 150, 0); c.drawPath(fold, paint((20, 10, 6), 0.35, stroke=16))
            arm = skia.Path(); arm.moveTo(j * 205, -555); arm.quadTo(j * 345, -390, j * 300, -300); arm.quadTo(j * 310, -240, j * 330, -195); c.drawPath(arm, paint(skin, 1, stroke=88))
            c.drawCircle(j * 335, -185, 50, paint(skin, 1))
        beads = skia.Path(); beads.moveTo(-105, -640); beads.quadTo(0, -330, 105, -640)
        dots = paint(tuple(v * (1 - 0.4 * n) for v in (92, 46, 28)), 1, stroke=30); dots.setPathEffect(skia.DashPathEffect.Make([1, 38], 0)); c.drawPath(beads, dots)
        c.drawOval(skia.Rect.MakeLTRB(-88, -905, 88, -665), paint(skin, 1))
        beard = skia.Path(); beard.moveTo(-88, -765); beard.quadTo(-78, -700, -92, -640); beard.quadTo(-30, -500, 4, -480); beard.quadTo(50, -520, 90, -640); beard.quadTo(78, -700, 88, -765)
        beard.quadTo(48, -705, 34, -748); beard.quadTo(0, -768, -34, -748); beard.quadTo(-48, -705, -88, -765); beard.close(); c.drawPath(beard, paint(hair, 1))
        crown = skia.Path(); crown.moveTo(-96, -770); crown.quadTo(-120, -930, 0, -940); crown.quadTo(120, -930, 96, -770); crown.quadTo(84, -888, 0, -896); crown.quadTo(-84, -888, -96, -770); crown.close()
        c.drawPath(crown, paint(hair, 1)); c.drawOval(skia.Rect.MakeLTRB(-78, -1030, 78, -915), paint(hair, 1))
        for j in range(3):
            c.drawLine(-32, -872 + 13 * j, 32, -872 + 13 * j, paint((226, 220, 208), 0.8 - 0.3 * n, stroke=7))   # ash on the forehead
        ink = paint(tuple(v * 0.55 for v in hair), 0.9, stroke=8)
        for j in (-1, 1):                                                      # closed eyes and brows
            eye = skia.Path(); eye.moveTo(j * 20, -806); eye.quadTo(j * 40, -794, j * 60, -808); c.drawPath(eye, ink)
            c.drawLine(j * 18, -829, j * 62, -833, ink)
        nose = skia.Path(); nose.moveTo(4, -812); nose.lineTo(-10, -768); nose.lineTo(8, -766); c.drawPath(nose, paint(tuple(v * 0.7 for v in skin), 1, stroke=7))
        edge = skia.Path(); edge.moveTo(-86, -850); edge.quadTo(-104, -780, -84, -700); edge.moveTo(-236, -560); edge.quadTo(-330, -420, -338, -300); edge.moveTo(-470, -60); edge.quadTo(-470, -165, -330, -186)
        c.drawPath(edge, lit); c.restore()

    def fire(self, c, x, y, k, t, flick):
        c.save(); c.translate(x, y); c.scale(k, k)
        for j in range(7):                                                     # smoke
            u = (t * 0.16 + j / 7) % 1
            c.drawCircle(60 * math.sin(u * 7 + j) + 150 * u, -260 - 1100 * u, 60 + 150 * u, paint((190, 186, 180), 0.17 * (1 - u) * min(1, u * 6), blur=48))
        c.drawOval(skia.Rect.MakeXYWH(-270, -40, 540, 100), paint((30, 24, 20), 0.9))
        for j, (p, q) in enumerate((((-250, 10), (190, -75)), ((250, 10), (-190, -75)), ((-160, 25), (170, 20)))):
            c.drawLine(*p, *q, paint((54, 36, 24), 1, stroke=54)); c.drawLine(p[0], p[1] - 14, q[0], q[1] - 14, paint((255, 110, 30), 0.35 * flick, stroke=12, blur=5))
        for size, rgb, b in ((1.0, (226, 74, 18), 16), (0.72, (250, 150, 34), 10), (0.42, (255, 232, 150), 6)):
            for j, dx in enumerate((-95, 0, 88)):
                h = (330, 470, 300)[j] * size * (0.86 + 0.14 * math.sin(t * (9 + 2.3 * j) + j * 2)); w = 120 * size
                sway = 38 * math.sin(t * (5.1 + j) + j)
                f = skia.Path(); f.moveTo(dx * size - w, -45); f.cubicTo(dx * size - w * 1.1, -45 - h * 0.45, dx * size - w * 0.1 + sway * 0.4, -45 - h * 0.55, dx * size + sway, -45 - h)
                f.cubicTo(dx * size + w * 0.3 + sway * 0.4, -45 - h * 0.6, dx * size + w * 1.1, -45 - h * 0.4, dx * size + w, -45); f.close()
                c.drawPath(f, paint(rgb, 0.92, blur=b))
        for j in range(12):
            u = (t * 0.55 + j * 0.37) % 1
            c.drawCircle((j * 97 % 260 - 130) + 70 * math.sin(u * 6 + j), -300 - 620 * u, 9 * (1 - u) + 2, paint((255, 190, 90), 1 - u))
        c.restore()


class Clock(Item):
    """A wall clock. hands: [(second, clock minutes)]; the hands glide between them."""
    z = 16

    def __init__(self, x, y, r, t_in, hands):
        super().__init__(t_in)
        self.x, self.y, self.r, self.hands = x, y, r, hands

    def cues(self):
        return [('pop', self.t_in, 0.6, {})]

    def draw(self, c, res, t):
        a = ease_out_cubic(ramp(t, self.t_in, 0.35))
        if a <= 0:
            return
        r, m = self.r, self.hands[0][1]
        for (t0, m0), (t1, m1) in zip(self.hands, self.hands[1:]):
            if t >= t0:
                m = m0 + (m1 - m0) * ease_in_out(ramp(t, t0, t1 - t0))
        c.save(); c.translate(self.x, self.y)
        c.drawCircle(30, 90, r * 1.1, paint((0, 0, 0), 0.55 * a, blur=80))
        c.drawCircle(0, 0, r * 1.12, paint((58, 38, 24), a)); c.drawCircle(0, 0, r * 1.02, paint((24, 16, 12), a)); c.drawCircle(0, 0, r, paint(PAPER, a))
        for k in range(60):
            s, q = math.sin(k * math.pi / 30), -math.cos(k * math.pi / 30); big = k % 5 == 0
            c.drawLine(s * r * 0.95, q * r * 0.95, s * r * (0.86 if big else 0.91), q * r * (0.86 if big else 0.91), paint(INK, a, stroke=r * (0.022 if big else 0.009)))
        for k in range(1, 13):
            s, q = math.sin(k * math.pi / 6), -math.cos(k * math.pi / 6)
            draw_text(c, res, str(k), s * r * 0.72, q * r * 0.72 + r * 0.075, r * 0.21, 'cond', INK, a, 0, 'center')
        for turn, long, wide, rgb in ((m / 720, 0.48, 0.055, INK), (m / 60, 0.8, 0.034, RED)):
            s, q = math.sin(turn * 2 * math.pi), -math.cos(turn * 2 * math.pi)
            c.drawLine(-s * r * 0.13, -q * r * 0.13 + 20, s * r * long, q * r * long + 20, paint((0, 0, 0), 0.3 * a, stroke=r * wide, blur=14))
            c.drawLine(-s * r * 0.13, -q * r * 0.13, s * r * long, q * r * long, paint(rgb, a, stroke=r * wide))
        c.drawCircle(0, 0, r * 0.055, paint(RED, a)); c.restore()


class HillRoad(Panel):
    """Drawn: a funeral procession on a hill road, seen as shapes only. sky: [(second, night 0..1)]; at night there are
    lanterns. walk: [(second, position)] of the bier across the picture, -0.5 left edge to 0.5 right edge."""

    def __init__(self, x, y, w, h, t_in, sky, walk, rot=0.4, crowd=9):
        super().__init__(x, y, w, h, t_in, rot)
        self.sky, self.walk, self.crowd = sky, walk, crowd
        rng = np.random.default_rng(31)
        self.stars, self.homes, self.pines, self.snow = rng.random((120, 3)), rng.random((46, 3)), rng.random((34, 3)), rng.random(40)

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        n = float(np.interp(t, [k[0] for k in self.sky], [k[1] for k in self.sky]))
        at = float(np.interp(t, [k[0] for k in self.walk], [k[1] for k in self.walk]))
        mixed = lambda day, dark: tuple(p + (q - p) * n for p, q in zip(day, dark))
        shade = lambda *rgb: skia.Color(*map(int, mixed(*rgb)))
        p = skia.Paint()
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, 0.12 * H)],
                    [shade((136, 160, 178), (7, 11, 26)), shade((238, 214, 178), (40, 56, 82))]))
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, -H / 2, W / 2, H / 2), p)
        for x, y, s in self.stars:
            c.drawCircle((x - 0.5) * W, (y * 0.42 - 0.5) * H, 7 + 9 * s, paint((235, 240, 250), n * (0.25 + 0.5 * s) * (0.7 + 0.3 * math.sin(t * 3 + s * 40))))

        def ridge(base, tall, seed, rgb, slide):
            path = skia.Path(); path.moveTo(-W / 2, H / 2)
            for k in range(41):
                v = k / 40 + slide * at
                y = base - tall * (0.5 + 0.3 * math.sin(v * 9 + seed) + 0.16 * math.sin(v * 23 + seed * 3) + 0.05 * math.sin(v * 61 + seed))
                path.lineTo(-W / 2 + k * W / 40, y * H)
            path.lineTo(W / 2, H / 2); path.close(); c.drawPath(path, paint(rgb, 1)); return path
        ridge(-0.06, 0.30, 1.2, mixed((226, 226, 224), (66, 80, 106)), 0.01)          # the snow range
        ridge(0.02, 0.20, 3.1, mixed((140, 152, 160), (30, 42, 62)), 0.03)
        town = ridge(0.12, 0.20, 5.3, mixed((92, 106, 104), (17, 25, 38)), 0.06)
        c.save(); c.clipPath(town, True)
        for x, y, s in self.homes:
            hx, hy = (x - 0.5 - 0.06 * at) * W, (-0.02 + 0.13 * y) * H
            c.drawRect(skia.Rect.MakeXYWH(hx, hy, 130 + 90 * s, 90), paint(mixed((206, 198, 182), (30, 36, 48)), 1))
            c.drawRect(skia.Rect.MakeXYWH(hx + 40, hy + 28, 34, 40), paint((255, 208, 120), n * (0.9 if s > 0.45 else 0.0)))
        c.restore()
        ridge(0.25, 0.14, 7.9, mixed((58, 70, 62), (9, 14, 20)), 0.10)
        for x, y, s in self.pines:
            px, py, k = (x - 0.5 - 0.10 * at) * W, (0.17 + 0.05 * y) * H, 300 + 330 * s
            for j in range(3):
                tri = skia.Path(); tri.moveTo(px, py - k * (1 - 0.24 * j)); tri.lineTo(px + k * (0.14 + 0.06 * j), py - k * (0.5 - 0.22 * j)); tri.lineTo(px - k * (0.14 + 0.06 * j), py - k * (0.5 - 0.22 * j)); tri.close()
                c.drawPath(tri, paint(mixed((44, 58, 50), (7, 11, 16)), 1))
        road = 0.21 * H
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, road, W / 2, H / 2), paint(mixed((150, 132, 108), (24, 24, 30)), 1))
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, road, W / 2, road + 60), paint(mixed((182, 166, 138), (40, 40, 48)), 1))
        for k in range(26):
            x = ((k / 26 + 0.03 * math.sin(k * 7) - 0.0) % 1 - 0.5) * W
            c.drawOval(skia.Rect.MakeXYWH(x, road + 200 + 900 * ((k * 0.37) % 1), 120 + 70 * (k % 3), 34), paint((16, 12, 10), 0.16))
        ink, foot, man = mixed((40, 34, 32), (8, 9, 14)), road + 640, 1.02
        x0 = at * W
        for k in range(self.crowd):                                                    # before and behind the bier
            side = 1 if k % 2 else -1
            self.person(c, x0 + side * (1330 + 520 * (k // 2) + 70 * math.sin(k * 5)), foot - 90 + 60 * (k % 3), man * (0.93 + 0.03 * (k % 3)), t * 6 + k * 1.7, ink, k)
        for dx, back in ((-640, 1), (640, 1)):
            self.person(c, x0 + dx + 90, foot - 80, man, t * 6 + dx, tuple(v * 0.8 for v in ink), 1)
        sway = 14 * math.sin(t * 6)
        top = foot - 890 * man + sway                                                  # the bier on their shoulders
        for dy in (-34, 40):
            c.drawLine(x0 - 960, top + dy, x0 + 960, top + dy, paint(mixed((96, 70, 42), (30, 22, 16)), 1, stroke=34))
        cloth = skia.Path(); cloth.moveTo(x0 - 640, top - 20); cloth.quadTo(x0 - 660, top - 190, x0 - 500, top - 215); cloth.quadTo(x0 - 380, top - 170, x0 - 250, top - 215)
        cloth.quadTo(x0 + 120, top - 250, x0 + 440, top - 165); cloth.quadTo(x0 + 640, top - 190, x0 + 660, top - 20); cloth.close()
        c.drawPath(cloth, paint(mixed((236, 230, 216), (104, 108, 122)), 1))
        for k in range(17):                                                            # marigolds over the cloth
            c.drawCircle(x0 - 560 + 70 * k, top - 62 - 26 * math.sin(k * 1.3), 27, paint(mixed((232, 148, 34), (120, 74, 30)), 1))
        for dx in (-700, 700):
            self.person(c, x0 + dx, foot, man, t * 6 + dx + 1.5, ink, 0)
        if n > 0.05:
            plus = skia.Paint(); plus.setBlendMode(skia.BlendMode.kPlus)
            for k, dx in enumerate((-2350, -1180, 1200, 2300)):
                lx, ly = x0 + dx + 40 * math.sin(t * 6 + k), foot - 420 + 18 * math.sin(t * 6 + k * 2); f = n * (0.88 + 0.12 * math.sin(t * 11 + k * 3))
                c.drawLine(lx, ly - 170, lx, ly - 60, paint((20, 18, 18), n, stroke=14))
                plus.setShader(skia.GradientShader.MakeRadial(skia.Point(lx, ly), 1250, [skia.Color(255, 160, 60, int(110 * f)), skia.Color(255, 120, 30, int(34 * f)), skia.Color(0, 0, 0, 0)], [0, 0.35, 1]))
                c.drawRect(skia.Rect.MakeXYWH(lx - 1250, ly - 1250, 2500, 2500), plus)
                c.drawRoundRect(skia.Rect.MakeXYWH(lx - 44, ly - 62, 88, 124), 18, 18, paint((255, 214, 130), n)); c.drawRect(skia.Rect.MakeXYWH(lx - 54, ly + 56, 108, 22), paint((20, 18, 18), n))

    def person(self, c, x, y, k, step, rgb, kind):
        Ghat.person(self, c, x, y, k, step, 0.62, rgb, 1 if kind % 3 == 1 else 2)


class Shmashan(Panel):
    """Drawn: a cremation ground in the hills at night. rain: [(second, 0..1)]; flashes: seconds of lightning;
    gone: second the shrouded body is no longer on the wood; men: [(second, 0 beside the wood .. 1 out of the picture)];
    nagas: [(second, 0 out of the picture .. 1 beside the wood)]; alive: second the chest begins to rise and fall."""

    def __init__(self, x, y, w, h, t_in, rain, flashes=(), gone=None, men=None, nagas=None, alive=None, rot=0.4):
        super().__init__(x, y, w, h, t_in, rot)
        self.rain, self.flashes, self.gone, self.men, self.nagas, self.alive = rain, flashes, gone, men, nagas, alive
        rng = np.random.default_rng(77)
        self.drops, self.clouds, self.pines, self.stones, self.pools = rng.random((300, 3)), rng.random((24, 4)), rng.random((26, 3)), rng.random((40, 3)), rng.random((26, 3))
        self.bolt = [(rng.uniform(-90, 90), i / 11) for i in range(12)]

    def cues(self):
        return [('impact', f, 0.7, {}) for f in self.flashes]

    def level(self, keys, t):
        return float(np.interp(t, [k[0] for k in keys], [k[1] for k in keys]))

    def inside(self, c, res, t, a):
        W, H, wet = self.w, self.h, self.level(self.rain, t)
        flash = max([math.exp(-(t - f) * 6) * (0.6 + 0.4 * math.cos((t - f) * 55)) for f in self.flashes if t >= f] or [0])
        lift = 0.8 * flash
        tone = lambda r, g, b: (r + (205 - r) * lift * 0.8, g + (218 - g) * lift * 0.8, b + (235 - b) * lift * 0.8)
        dim = lambda r, g, b: (r + 60 * lift, g + 68 * lift, b + 80 * lift)
        p = skia.Paint()
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, 0.12 * H)], [skia.Color(*map(int, tone(8, 12, 26))), skia.Color(*map(int, tone(44, 60, 84)))]))
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, -H / 2, W / 2, H / 2), p)
        if wet < 0.4:
            for x, y, s in self.stones:
                c.drawCircle((x - 0.5) * W, (y * 0.4 - 0.5) * H, 7 + 8 * s, paint((235, 240, 250), (0.4 - wet) * (0.7 + 0.3 * math.sin(t * 3 + s * 40))))
        for q in self.clouds:
            x = ((q[0] * W * 1.5 + t * 190 * (0.4 + q[3])) % (W * 1.5)) - W * 0.75
            c.drawOval(skia.Rect.MakeXYWH(x - 800, -H / 2 - 420 + q[1] * H * 0.24, 1700, 560 + 300 * q[2]), paint(tone(14, 18, 30), 0.25 + 0.5 * wet, blur=120))
        if flash > 0.12:
            b = skia.Path(); b.moveTo(-1700, -H / 2)
            for dx, f in self.bolt:
                b.lineTo(-1700 + dx * 3 + 600 * f, -H / 2 + 100 + H * 0.5 * f)
            c.drawPath(b, paint((190, 215, 255), min(1, flash), stroke=80, blur=50)); c.drawPath(b, paint((255, 255, 255), min(1, flash * 1.3), stroke=22))
        for base, tall, seed, rgb in ((0.03, 0.24, 2.2, (34, 46, 68)), (0.12, 0.17, 5.0, (20, 29, 44)), (0.2, 0.1, 8.1, (12, 18, 27))):
            path = skia.Path(); path.moveTo(-W / 2, H / 2)
            for k in range(41):
                v = k / 40
                path.lineTo((v - 0.5) * W, (base - tall * (0.5 + 0.3 * math.sin(v * 9 + seed) + 0.16 * math.sin(v * 23 + seed * 3) + 0.05 * math.sin(v * 61 + seed))) * H)
            path.lineTo(W / 2, H / 2); path.close(); c.drawPath(path, paint(dim(*rgb), 1))
        wind = wet * (70 + 60 * math.sin(t * 2.3))
        for x, y, s in self.pines:
            px, py, k = (x - 0.5) * W, (0.17 + 0.04 * y) * H, 520 + 520 * s
            if abs(px - 500) < 1300:
                continue
            for j in range(3):
                tri = skia.Path(); tri.moveTo(px - wind * (3 - j) / 2.2, py - k * (1 - 0.24 * j)); tri.lineTo(px + k * (0.15 + 0.06 * j), py - k * (0.5 - 0.22 * j)); tri.lineTo(px - k * (0.15 + 0.06 * j), py - k * (0.5 - 0.22 * j)); tri.close()
                c.drawPath(tri, paint(dim(8, 13, 19), 1))
        ground = 0.17 * H
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, ground), skia.Point(0, H / 2)], [skia.Color(*map(int, dim(38, 38, 44))), skia.Color(*map(int, dim(20, 20, 25)))]))
        c.drawRect(skia.Rect.MakeLTRB(-W / 2, ground, W / 2, H / 2), p)
        for x, y, s in self.stones:
            c.drawOval(skia.Rect.MakeXYWH((x - 0.5) * W, ground + 80 + 1400 * y, 90 + 160 * s, 36 + 30 * s), paint(dim(52, 52, 58), 0.7))
        for x, y, s in self.pools:
            c.drawOval(skia.Rect.MakeXYWH((x - 0.5) * W, ground + 330 + 1150 * y, 420 + 500 * s, 40 + 36 * s), paint(tone(92, 112, 138), 0.38 * min(1, wet * 1.5)))
        if self.men:                                                                   # the bearers: beside the wood, then away for shelter
            u = self.level(self.men, t); going = abs(self.level(self.men, t + 0.1) - u) > 0.004
            for k, home in enumerate((-1750, -1180, 1900, 2450, 3000)):
                x = home + u * (5200 + 500 * (k % 3)) + 40 * math.sin(k * 4)
                Ghat.person(self, c, x, ground + 830 + 70 * (k % 2), 1.0 + 0.04 * (k % 2), t * (13 if going else 1) + k * 1.9, 1.35 if going else 0.12, dim(7, 9, 14), 2 if k % 2 else 1)
        bx, by = 420, ground + 1010                                                     # the wood
        c.drawOval(skia.Rect.MakeXYWH(bx - 1150, by - 60, 2300, 210), paint((0, 0, 0), 0.5, blur=50))
        for dx in (-860, 860):
            c.drawLine(bx + dx, by + 20, bx + dx, by - 960, paint(dim(40, 27, 18), 1, stroke=74))
        for row in range(5):
            for k in range(6 - row % 2):
                x = bx - 730 + 290 * k + 145 * (row % 2)
                c.drawCircle(x, by - 70 - 122 * row, 70, paint(dim(74, 49, 30), 1)); c.drawCircle(x, by - 70 - 122 * row, 45, paint(dim(112, 78, 48), 1)); c.drawCircle(x, by - 70 - 122 * row, 18, paint(dim(74, 49, 30), 1))
            c.drawLine(bx - 960, by - 10 - 122 * row, bx + 960, by - 16 - 122 * row, paint(dim(52, 34, 21), 1, stroke=30))
        top = by - 660
        if self.gone is None or t < self.gone:
            breath = 26 * max(0, math.sin((t - self.alive) * 2.6)) if self.alive is not None and t > self.alive else 0
            cloth = skia.Path(); cloth.moveTo(bx - 760, top); cloth.quadTo(bx - 790, top - 190, bx - 620, top - 225); cloth.quadTo(bx - 480, top - 180, bx - 350, top - 225 - breath)
            cloth.quadTo(bx - 40, top - 262 - breath * 2, bx + 330, top - 190); cloth.quadTo(bx + 640, top - 200, bx + 760, top - 235); cloth.quadTo(bx + 830, top - 110, bx + 790, top); cloth.close()
            c.drawPath(cloth, paint(tone(172, 176, 184), 1))
            for k in range(3):
                fold = skia.Path(); fold.moveTo(bx - 480 + 330 * k, top - 200 - breath); fold.quadTo(bx - 420 + 330 * k, top - 90, bx - 520 + 330 * k, top - 10); c.drawPath(fold, paint((60, 64, 76), 0.45, stroke=13))
            for k in range(15):
                c.drawCircle(bx - 420 + 62 * k, top - 92 - 22 * math.sin(k * 1.3) - breath, 25, paint(dim(176, 104, 34), 1))
            if breath and self.alive is not None:                                       # a breath in the cold air
                v = ((t - self.alive) * 2.6 / (2 * math.pi)) % 1
                c.drawCircle(bx - 640 - 130 * v, top - 330 - 330 * v, 70 + 150 * v, paint((216, 226, 238), 0.42 * (1 - v), blur=45))
        else:                                                                          # only the cloth's flowers are left
            for k in range(7):
                c.drawCircle(bx - 640 + 215 * k, by - 640 + 16 * math.sin(k * 3) + (700 if k in (1, 5) else 0), 25, paint(dim(150, 88, 30), 1))
        if self.nagas:
            u = self.level(self.nagas, t); going = abs(self.level(self.nagas, t + 0.1) - u) > 0.003
            for k, home in enumerate((-2650, -2050, -1500, -1000)):
                self.naga(c, home - (1 - u) * 3900 + 30 * math.sin(k * 5), ground + 900 + 60 * (k % 2), 1.02 + 0.03 * (k % 2), t * 6 + k * 1.7, 0.7 if going else 0.08, dim(9, 10, 15), k)
            lx, ly = -1000 + 330 - (1 - u) * 3900, ground + 360
            plus = skia.Paint(); plus.setBlendMode(skia.BlendMode.kPlus); f = 0.86 + 0.14 * math.sin(t * 13)
            plus.setShader(skia.GradientShader.MakeRadial(skia.Point(lx, ly), 2300, [skia.Color(255, 160, 60, int(135 * f)), skia.Color(255, 120, 30, int(44 * f)), skia.Color(0, 0, 0, 0)], [0, 0.35, 1]))
            c.drawRect(skia.Rect.MakeXYWH(lx - 2300, ly - 2300, 4600, 4600), plus)
            c.drawLine(lx - 40, ly + 420, lx, ly, paint((40, 26, 16), 1, stroke=34))
            for size, rgb in ((1.0, (232, 96, 24)), (0.6, (255, 214, 110))):
                fl = skia.Path(); fl.moveTo(lx - 75 * size, ly); fl.quadTo(lx - 95 * size, ly - 150 * size, lx + 30 * math.sin(t * 9), ly - 330 * size * f); fl.quadTo(lx + 95 * size, ly - 150 * size, lx + 75 * size, ly); fl.close()
                c.drawPath(fl, paint(rgb, 0.95, blur=8))
        for x0, y0, z0 in self.drops:
            if z0 > wet:
                continue
            s = 0.5 + z0; y = ((y0 * H + t * 7000 * s) % (H + 500)) - H / 2 - 250; x = ((x0 * W * 1.3 - t * 1500 * s) % (W * 1.3)) - W * 0.65
            c.drawLine(x, y, x - 75 * s, y + 340 * s, paint((205, 222, 236), 0.28 + 0.25 * y0, stroke=10))

    def naga(self, c, x, y, k, step, moving, rgb, n):
        """An ascetic as a shape: piled hair, a wrap round the waist, a trident for the first of them."""
        Ghat.person(self, c, x, y, k, step, moving, rgb, 2)
        c.save(); c.translate(x, y); c.scale(k, k); ink = paint(rgb, 1)
        c.drawOval(skia.Rect.MakeLTRB(-74, -1150, 74, -985), ink)
        for j in (-1, 1):
            c.drawLine(j * 48, -985, j * 92, -720, paint(rgb, 1, stroke=34))
        beard = skia.Path(); beard.moveTo(-52, -900); beard.lineTo(0, -730); beard.lineTo(52, -900); beard.close(); c.drawPath(beard, ink)
        if n == 1:
            c.drawLine(-250, 0, -250, -1330, paint(rgb, 1, stroke=24))
            for j in (-1, 0, 1):
                c.drawLine(-250 + 78 * j, -1330 - (90 if j == 0 else 0), -250 + 78 * j, -1520 - (70 if j == 0 else 0), paint(rgb, 1, stroke=20))
            c.drawLine(-338, -1330, -162, -1330, paint(rgb, 1, stroke=20)); c.drawLine(-250, -1330, -250, -1450, paint(rgb, 1, stroke=20))
        c.restore()


class Haathi(Panel):
    """Drawn: an elephant carries the ascetic across the plain. walk: [(second, position)], -0.5 left edge to 0.5 right edge."""

    def __init__(self, x, y, w, h, t_in, walk, rot=0.4):
        super().__init__(x, y, w, h, t_in, rot)
        self.walk = walk
        rng = np.random.default_rng(8)
        self.palms, self.reeds, self.birds = rng.random((17, 3)), rng.random((90, 3)), rng.random((7, 3))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h
        at = float(np.interp(t, [k[0] for k in self.walk], [k[1] for k in self.walk]))
        rect, far, road = skia.Rect.MakeLTRB, 0.10 * H, 0.27 * H
        p = skia.Paint()
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, far)], [skia.Color(120, 146, 160), skia.Color(246, 208, 150)]))
        c.drawRect(rect(-W / 2, -H / 2, W / 2, far + 10), p)
        c.drawCircle(0.27 * W, far - 560, 620, paint((255, 214, 150), 0.6, blur=200)); c.drawCircle(0.27 * W, far - 560, 250, paint((255, 240, 208), 1))
        for x, y, s in self.birds:
            bx, by, f = ((x + 0.012 * t) % 1 - 0.5) * W, (-0.36 + 0.16 * y) * H, 26 * math.sin(t * 7 + s * 9)
            q = skia.Path(); q.moveTo(bx - 70, by - f); q.quadTo(bx - 25, by - 20, bx, by); q.quadTo(bx + 25, by - 20, bx + 70, by - f); c.drawPath(q, paint((60, 56, 54), 0.8, stroke=11))
        c.drawRect(rect(-W / 2, far - 40, W / 2, far + 40), paint((122, 122, 98), 1))
        for x, y, s in self.palms:                                                     # far date palms and huts
            px, k = ((x - 0.06 * at) - 0.5) * W, 0.55 + 0.6 * s
            ink = paint((92, 96, 78), 1, stroke=30 * k); top = far - 760 * k
            c.drawLine(px, far, px + 40 * k, top, ink)
            for j in range(9):
                g = math.pi * (0.02 + 0.12 * j) + 0.03 * math.sin(t * 1.3 + j); q = skia.Path(); q.moveTo(px + 40 * k, top)
                q.quadTo(px + 40 * k + 170 * k * math.cos(g), top - 210 * k * math.sin(g) - 40 * k, px + 40 * k + 320 * k * math.cos(g), top - 200 * k * math.sin(g) + 110 * k); c.drawPath(q, ink)
            if s > 0.55:
                hut = skia.Path(); hut.moveTo(px + 260, far); hut.lineTo(px + 260, far - 190); hut.lineTo(px + 200, far - 190); hut.quadTo(px + 480, far - 470, px + 760, far - 190); hut.lineTo(px + 700, far - 190); hut.lineTo(px + 700, far); hut.close()
                c.drawPath(hut, paint((104, 94, 74), 1))
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, far), skia.Point(0, road)], [skia.Color(156, 152, 104), skia.Color(110, 120, 74)]))
        c.drawRect(rect(-W / 2, far, W / 2, road + 40), p)
        for k in range(5):
            c.drawLine(-W / 2, far + 60 + 40 * k * (1 + 0.4 * k), W / 2, far + 60 + 40 * k * (1 + 0.4 * k), paint((78, 90, 54), 0.35, stroke=10 + 4 * k))
        c.drawRect(rect(-W / 2, road, W / 2, H / 2), paint((168, 140, 104), 1)); c.drawRect(rect(-W / 2, road, W / 2, road + 55), paint((194, 168, 130), 1))
        for k in range(26):
            c.drawOval(skia.Rect.MakeXYWH(((k / 26 + 0.03 * math.sin(k * 7)) % 1 - 0.5) * W, road + 150 + 850 * ((k * 0.37) % 1), 120 + 70 * (k % 3), 34), paint((70, 50, 32), 0.2))
        x0, foot, step = at * W, road + 560, t * 3.4
        for k, dx in enumerate((-2500, -1950, 2050)):                                  # people walking along
            Ghat.person(self, c, x0 + dx, foot - 120, 0.92 + 0.04 * k, step * 1.9 + k * 2, 0.7, (52, 42, 38), k + 1)
        self.elephant(c, x0, foot, 1.05, step)
        Ghat.person(self, c, x0 + 1550, foot + 130, 1.0, step * 1.9, 0.7, (40, 32, 30), 0)
        for x, y, s in self.reeds:                                                     # grass in front
            gx, gy = (x - 0.5) * W, H / 2 + 20; lean = 50 * math.sin(t * 1.2 + x * 20)
            c.drawLine(gx, gy, gx + lean + 60 * (y - 0.5), gy - 170 - 260 * s, paint((66, 72, 42), 0.95, stroke=20))

    def elephant(self, c, x, y, k, step):
        hide, dark = (84, 78, 76), (62, 57, 56)
        c.save(); c.translate(x, y + 10 * math.sin(step * 2)); c.scale(k, k)
        c.drawOval(skia.Rect.MakeXYWH(-1150, -50, 2350, 130), paint((40, 26, 16), 0.45, blur=40))
        def leg(lx, phase, rgb):
            s = math.sin(step + phase); fx, lift = lx + 150 * s, 60 * max(0, math.cos(step + phase))
            q = skia.Path(); q.moveTo(lx, -820); q.quadTo(lx + 60 * s + 40, -430, fx, -90 - lift); c.drawPath(q, paint(rgb, 1, stroke=250))
            c.drawRoundRect(rect(fx - 140, -150 - lift, fx + 150, 6 - lift), 46, 46, paint(rgb, 1))
            for j in range(3):
                c.drawOval(skia.Rect.MakeXYWH(fx + 10 + 44 * j, -34 - lift, 36, 34), paint((176, 166, 150), 0.8))
        rect = skia.Rect.MakeLTRB
        leg(-560, 2.2, dark); leg(480, 5.4, dark)
        tail = skia.Path(); tail.moveTo(-900, -1180); tail.quadTo(-1030, -900, -960 + 50 * math.sin(step), -620); c.drawPath(tail, paint(dark, 1, stroke=42)); c.drawCircle(-960 + 50 * math.sin(step), -590, 44, paint((36, 32, 32), 1))
        body = skia.Path(); body.moveTo(-930, -1000); body.cubicTo(-960, -1420, -640, -1560, -260, -1590); body.cubicTo(120, -1640, 420, -1580, 640, -1440); body.lineTo(720, -800)
        body.cubicTo(500, -560, 100, -520, -260, -560); body.cubicTo(-560, -590, -900, -640, -930, -1000); body.close(); c.drawPath(body, paint(hide, 1))
        leg(-700, 5.4, hide); leg(380, 2.2, hide)
        sway = 60 * math.sin(step * 0.9)
        trunk = skia.Path(); trunk.moveTo(1080, -1260); trunk.cubicTo(1270, -1050, 1210, -700, 1180 + sway, -470); trunk.quadTo(1170 + sway, -250, 1330 + sway, -260)
        for w2, part in ((190, 0.0), (150, 0.35), (120, 0.6)):                         # a trunk that thins
            m = skia.PathMeasure(trunk, False); seg = skia.Path(); m.getSegment(m.getLength() * part, m.getLength(), seg, True); c.drawPath(seg, paint(hide, 1, stroke=w2 if part else 200))
        head = skia.Path(); head.moveTo(600, -1420); head.cubicTo(660, -1720, 860, -1800, 980, -1700); head.cubicTo(1140, -1640, 1210, -1420, 1170, -1230); head.cubicTo(1140, -1030, 980, -930, 860, -960); head.cubicTo(700, -960, 600, -1120, 600, -1420); head.close()
        c.drawPath(head, paint(hide, 1))
        tusk = skia.Path(); tusk.moveTo(1040, -1010); tusk.quadTo(1180, -800, 1400, -850); tusk.quadTo(1200, -730, 1000, -950); tusk.close(); c.drawPath(tusk, paint((232, 222, 200), 1))
        c.drawCircle(1040, -1370, 24, paint((22, 18, 18), 1)); c.drawCircle(1047, -1377, 7, paint((240, 236, 226), 1))
        flap = 60 * math.sin(step * 0.8)
        ear = skia.Path(); ear.moveTo(800, -1580); ear.cubicTo(640 - flap, -1660, 430 - flap, -1450, 480 - flap, -1200); ear.cubicTo(510 - flap, -1010, 660, -900, 740, -960); ear.cubicTo(820, -1080, 880, -1380, 800, -1580); ear.close()
        c.drawPath(ear, paint(dark, 1)); c.drawPath(ear, paint((44, 40, 40), 0.7, stroke=14))
        cloth = skia.Path(); cloth.moveTo(-560, -1560); cloth.quadTo(-100, -1680, 330, -1610); cloth.lineTo(390, -960); cloth.quadTo(-80, -900, -590, -960); cloth.close()
        c.drawPath(cloth, paint((138, 34, 30), 1)); c.drawPath(cloth, paint((222, 170, 66), 1, stroke=34))
        for j in range(9):
            c.drawCircle(-530 + 112 * j, -915 + 10 * math.sin(j), 26, paint((222, 170, 66), 1))
        c.drawRoundRect(rect(-440, -1760, 190, -1610), 50, 50, paint((96, 62, 40), 1))
        Ghat.sadhu(self, c, -120, -1740, 0.86, 0.12, 0.0)                               # the ascetic on the pad
        c.save(); c.translate(620, -1560)                                              # the mahout on the neck
        c.drawLine(0, -40, 130, 260, paint((206, 196, 176), 1, stroke=96)); c.drawLine(-10, -60, -10, -330, paint((224, 216, 198), 1, stroke=170)); c.drawLine(10, -330, 190, -150, paint((112, 78, 58), 1, stroke=56))
        c.drawOval(rect(-70, -560, 70, -400), paint((112, 78, 58), 1)); c.drawOval(rect(-92, -600, 92, -480), paint((178, 62, 40), 1)); c.drawLine(190, -150, 330, -60, paint((60, 42, 30), 1, stroke=20)); c.restore()
        c.restore()


class Sabha(Panel):
    """Drawn: a crowd before a columned house, and one man on its steps. rise: when he steps forward; hands: when arms go up.
    Everyone is a shape seen from behind; the house is not a portrait of the real palace."""

    def __init__(self, x, y, w, h, t_in, rise, hands, rot=-0.3):
        super().__init__(x, y, w, h, t_in, rot)
        self.rise, self.hands = rise, hands
        self.heads = np.random.default_rng(5).random((90, 4))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; rect, base = skia.Rect.MakeLTRB, 0.17 * H
        p = skia.Paint(); p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, -H / 2), skia.Point(0, base)], [skia.Color(96, 112, 128), skia.Color(236, 196, 142)])); c.drawRect(rect(-W / 2, -H / 2, W / 2, H / 2), p)
        wall, lit, dark = paint((186, 160, 128), 1), paint((222, 200, 168), 1), paint((70, 54, 46), 1)
        c.drawRect(rect(-3700, -1500, 3700, base), wall); c.drawRect(rect(-3800, -1560, 3800, -1440), lit); c.drawRect(rect(-3800, -330, 3800, -230), lit)
        for k in range(-7, 8):                                                         # two floors of arches
            for top, low in ((-1290, -330), (-60, base)):
                cx = k * 490; q = skia.Path(); q.moveTo(cx - 150, low); q.lineTo(cx - 150, top + 150); q.arcTo(rect(cx - 150, top, cx + 150, top + 300), 180, 180, False); q.lineTo(cx + 150, low); q.close(); c.drawPath(q, dark)
        for k in range(-8, 8):
            cx = k * 490 + 245
            for top, low in ((-1440, -330), (-230, base)):
                c.drawRect(rect(cx - 48, top, cx + 48, low), lit); c.drawRect(rect(cx - 80, top, cx + 80, top + 60), lit); c.drawRect(rect(cx + 14, top, cx + 48, low), paint((150, 126, 100), 0.7))
        gable = skia.Path(); gable.moveTo(-1250, -1560); gable.lineTo(0, -2060); gable.lineTo(1250, -1560); gable.close(); c.drawPath(gable, wall); c.drawPath(gable, paint((222, 200, 168), 1, stroke=50))
        for j in range(4):
            c.drawRect(rect(-1250 - 170 * j, base + 85 * j, 1250 + 170 * j, base + 85 * (j + 1)), paint(tuple(v - 14 * j for v in (206, 184, 152)), 1)); c.drawLine(-1250 - 170 * j, base + 85 * j, 1250 + 170 * j, base + 85 * j, paint((90, 70, 54), 0.6, stroke=9))
        u = ease_in_out(ramp(t, self.rise, 0.9)); fx, fy = 0, base + 30 + 190 * u; k = 1.0 + 0.12 * u
        c.drawCircle(0, fy - 520, 900, paint((255, 226, 170), 0.30 * u, blur=260))
        c.save(); c.translate(fx, fy); c.scale(k, k)                                    # the man: beard, long hair, plain cloth
        skin, hair = (142, 118, 98), (44, 34, 30)
        c.drawOval(rect(-230, -30, 230, 40), paint((0, 0, 0), 0.4, blur=24))
        for s in (-1, 1): c.drawLine(s * 55, -330, s * 65, -10, paint(skin, 1, stroke=74))
        c.drawOval(rect(-120, -1010, 120, -690), paint(hair, 1))
        q = skia.Path(); q.moveTo(-150, -800); q.quadTo(0, -850, 150, -800); q.lineTo(120, -480); q.lineTo(-120, -480); q.close(); c.drawPath(q, paint(skin, 1))
        q = skia.Path(); q.moveTo(-125, -520); q.lineTo(125, -520); q.lineTo(170, -150); q.lineTo(-170, -150); q.close(); c.drawPath(q, paint((198, 112, 48), 1))
        lift = ease_in_out(ramp(t, self.hands - 0.2, 0.5))
        c.drawLine(-140, -770, -205, -450, paint(skin, 1, stroke=54)); c.drawLine(140, -770, 215, -610, paint(skin, 1, stroke=54)); c.drawLine(215, -610, 150 - 60 * lift, -480 - 200 * lift, paint(skin, 1, stroke=50))
        c.drawOval(rect(-70, -1000, 70, -820), paint(skin, 1)); c.drawOval(rect(-78, -1035, 78, -948), paint(hair, 1))
        q = skia.Path(); q.moveTo(-72, -880); q.quadTo(0, -835, 72, -880); q.quadTo(66, -740, 0, -680); q.quadTo(-66, -740, -72, -880); q.close(); c.drawPath(q, paint(hair, 1)); c.restore()
        up = ease_out_cubic(ramp(t, self.hands, 0.7))
        for j, (x, y, s, v) in enumerate(sorted(self.heads.tolist(), key=lambda r: r[1])):   # the crowd, from behind
            gap = 1.0 if abs(x - 0.5) > 0.075 else 1.6
            gx, gy, z = (x - 0.5) * W * gap, (0.285 + 0.25 * y) * H, 0.75 + 0.75 * y
            gy += 12 * math.sin(t * 1.7 + v * 40) - 34 * up * (0.5 + 0.5 * math.sin(t * 9 + v * 30)); d = 1 - 0.55 * y
            shade = tuple(int(q * d) for q in ((96, 78, 66), (120, 104, 88), (84, 66, 62), (134, 112, 82))[j % 4])
            c.save(); c.translate(gx, gy); c.scale(z, z)
            if v > 0.62 and up > 0:
                c.drawLine(140, 60, 215, -350 * up, paint(shade, 1, stroke=84)); c.drawLine(205, -270 * up, 222, -400 * up, paint((128, 92, 70), 1, stroke=56)); c.drawCircle(226, -430 * up, 42, paint((128, 92, 70), 1))
            c.drawRoundRect(rect(-190, -40, 190, 1500), 120, 120, paint(shade, 1)); c.drawOval(rect(-88, -235, 88, -10), paint((40, 30, 27), 1))
            if j % 3 == 0: c.drawOval(rect(-112, -262, 112, -110), paint(tuple(int(q * (d + 0.25)) for q in ((172, 150, 120), (150, 70, 52), (190, 178, 156))[j // 3 % 3]), 1))
            c.restore()


class Adaalat(Panel):
    """Drawn courtroom, 1930s: a judge on his bench, a man in the witness box, lawyers and a full gallery, all seen as shapes.
    speak: seconds at which the man in the box raises his hand; box: 0 empty, 1 the claimant, as [(second, value)]."""

    def __init__(self, x, y, w, h, t_in, box, speak=(), rot=0.3, cloth=(214, 200, 172)):
        super().__init__(x, y, w, h, t_in, rot)
        self.box, self.speak, self.cloth = box, speak, cloth
        self.heads = np.random.default_rng(17).random((46, 3))

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; rect = skia.Rect.MakeLTRB; floor = 0.24 * H
        c.drawRect(rect(-W / 2, -H / 2, W / 2, H / 2), paint((150, 128, 100), 1)); c.drawRect(rect(-W / 2, 0.02 * H, W / 2, floor), paint((92, 60, 38), 1)); c.drawRect(rect(-W / 2, 0.02 * H - 40, W / 2, 0.02 * H + 30), paint((120, 82, 52), 1))
        for k in range(24):
            c.drawLine(-W / 2 + k * 400, 0.02 * H + 30, -W / 2 + k * 400, floor, paint((58, 36, 22), 0.5, stroke=14))
        for wx in (-3300, 3300):                                                       # tall windows and their light
            c.drawRect(rect(wx - 420, -1980, wx + 420, -240), paint((92, 60, 38), 1)); c.drawRect(rect(wx - 360, -1920, wx + 360, -300), paint((250, 232, 192), 1))
            for q in (-120, 120): c.drawLine(wx + q, -1920, wx + q, -300, paint((92, 60, 38), 1, stroke=30))
            for q in (-1380, -840): c.drawLine(wx - 360, q, wx + 360, q, paint((92, 60, 38), 1, stroke=30))
            s = -1 if wx > 0 else 1; ray = skia.Path(); ray.moveTo(wx - 360, -1920); ray.lineTo(wx + 360, -1920); ray.lineTo(wx + 360 + s * 1900, floor + 500); ray.lineTo(wx - 360 + s * 1500, floor + 500); ray.close(); c.drawPath(ray, paint((255, 236, 190), 0.13, blur=60))
        spin = t * 3.2                                                                 # a slow ceiling fan
        c.drawLine(0, -H / 2, 0, -2020, paint((40, 28, 22), 1, stroke=26))
        for j in range(4):
            c.drawLine(0, -2010, 760 * math.cos(spin + j * math.pi / 2), -2010 + 90 * math.sin(spin + j * math.pi / 2), paint((60, 42, 32), 1, stroke=64))
        c.drawCircle(0, -2010, 80, paint((40, 28, 22), 1)); c.drawRect(rect(-W / 2, floor, W / 2, H / 2), paint((112, 82, 58), 1))
        c.drawRect(rect(-1150, -1450, 1150, -200), paint((74, 46, 28), 1)); c.drawRect(rect(-1230, -1530, 1230, -1430), paint((126, 84, 52), 1))   # canopy behind the judge
        c.save(); c.translate(0, -250); nod = 8 * math.sin(t * 1.1)                    # the judge
        robe = skia.Path(); robe.moveTo(-330, 120); robe.quadTo(-330, -330, -120, -420); robe.lineTo(120, -420); robe.quadTo(330, -330, 330, 120); robe.close(); c.drawPath(robe, paint((30, 27, 28), 1))
        bands = skia.Path(); bands.moveTo(-30, -420); bands.lineTo(30, -420); bands.lineTo(62, -210); bands.lineTo(-62, -210); bands.close(); c.drawPath(bands, paint((236, 230, 216), 1))
        c.drawOval(rect(-98, -680 + nod, 98, -400 + nod), paint((146, 106, 80), 1)); cap = skia.Path(); cap.moveTo(-104, -560 + nod); cap.quadTo(-110, -720 + nod, 0, -720 + nod); cap.quadTo(110, -720 + nod, 104, -560 + nod); cap.quadTo(70, -640 + nod, 0, -640 + nod); cap.quadTo(-70, -640 + nod, -104, -560 + nod); cap.close(); c.drawPath(cap, paint((54, 46, 44), 1))
        for s in (-1, 1): c.drawCircle(s * 40, -548 + nod, 27, paint((40, 32, 30), 1, stroke=8))
        c.restore()
        c.drawRect(rect(-1450, -230, 1450, floor - 40), paint((104, 66, 40), 1)); c.drawRect(rect(-1540, -290, 1540, -200), paint((146, 98, 60), 1))
        for k in range(-2, 3): c.drawRect(rect(k * 540 - 220, -100, k * 540 + 220, floor - 160), paint((82, 50, 30), 1, stroke=22))
        for j in range(4): c.drawRect(rect(-1000 + 14 * (j % 2), -330 - 44 * j, -560 + 10 * j, -290 - 44 * j), paint(((206, 190, 158), (170, 146, 110))[j % 2], 1))
        c.drawLine(520, -300, 720, -430, paint((230, 226, 214), 1, stroke=16)); c.drawOval(rect(470, -330, 580, -285), paint((28, 26, 30), 1))
        here = float(np.interp(t, [k[0] for k in self.box], [k[1] for k in self.box]))
        bx, foot = 2350, floor + 230                                                   # the witness box
        if here > 0:
            up = max([math.exp(-((t - s - 0.5) / 0.55) ** 2) for s in self.speak], default=0.0); skin = (176, 136, 106)
            c.save(); c.translate(bx + 500 * (1 - here), foot - 330); c.scale(1.05, 1.05); breathe = 5 * math.sin(t * 2)
            c.drawOval(rect(-120, -830 + breathe, 120, -480), paint((44, 34, 30), 1)); torso = skia.Path(); torso.moveTo(-190, 200); torso.quadTo(-200, -500, -90, -590); torso.lineTo(90, -590); torso.quadTo(200, -500, 190, 200); torso.close(); c.drawPath(torso, paint(self.cloth, 1))
            c.drawLine(-165, -480, -215, -130, paint(self.cloth, 1, stroke=74)); c.drawLine(165, -480, 240, -330 - 160 * up, paint(self.cloth, 1, stroke=74)); c.drawLine(240, -330 - 160 * up, 210 + 60 * up, -140 - 560 * up, paint(skin, 1, stroke=54))
            c.drawOval(rect(-72, -800 + breathe, 72, -590), paint(skin, 1)); c.drawOval(rect(-82, -838 + breathe, 82, -768 + breathe), paint((44, 34, 30), 1)); beard = skia.Path(); beard.moveTo(-72, -668); beard.quadTo(0, -600, 72, -668); beard.quadTo(66, -540, 0, -480); beard.quadTo(-66, -540, -72, -668); beard.close(); c.drawPath(beard, paint((44, 34, 30), 1)); c.restore()
        c.drawRect(rect(bx - 430, foot - 620, bx + 430, foot + 60), paint((118, 76, 46), 1)); c.drawRect(rect(bx - 480, foot - 690, bx + 480, foot - 600), paint((156, 106, 66), 1))
        for k in range(-3, 4): c.drawLine(bx + k * 120, foot - 590, bx + k * 120, foot + 30, paint((78, 48, 30), 1, stroke=24))
        for k, lx in enumerate((-2350, -1750)):                                        # two lawyers, gowns
            Ghat.person(self, c, lx, floor + 330, 1.02, 0.4 + 0.1 * math.sin(t * 1.4 + k), 0.4, (34, 30, 32), 2)
            c.drawRect(rect(lx + 60, floor - 470, lx + 210, floor - 260), paint((226, 216, 192), 1))
        for j, (x, y, s) in enumerate(sorted(self.heads.tolist(), key=lambda r: r[1])):   # the gallery from behind
            gx, gy, z = (x - 0.5) * W, (0.335 + 0.17 * y) * H + 8 * math.sin(t * 1.5 + s * 30), 0.9 + 0.6 * y; d = 0.8 - 0.4 * y
            shade = tuple(int(q * d) for q in ((104, 84, 70), (150, 134, 112), (84, 70, 68))[j % 3])
            c.save(); c.translate(gx, gy); c.scale(z, z); c.drawRoundRect(rect(-190, -40, 190, 1500), 120, 120, paint(shade, 1)); c.drawOval(rect(-88, -235, 88, -10), paint((36, 28, 26), 1)); c.restore()


class Aankh(Panel):
    """Drawn eye, close. colour: [(second, (r, g, b))] for the iris."""

    def __init__(self, x, y, w, h, t_in, colour, rot=0.4, look=0.0):
        super().__init__(x, y, w, h, t_in, rot)
        self.colour, self.look = colour, look

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; k = min(W, H * 1.55) / 3000; rect = skia.Rect.MakeLTRB
        c.drawRect(rect(-W / 2, -H / 2, W / 2, H / 2), paint((150, 112, 86), 1)); c.save(); c.scale(k, k)
        rgb = tuple(float(np.interp(t, [q[0] for q in self.colour], [q[1][j] for q in self.colour])) for j in range(3))
        for r, q in ((1500, 0.25), (1150, 0.25)): c.drawOval(rect(-r, -0.55 * r, r, 0.55 * r), paint((96, 64, 48), q, blur=120))
        phase = (t * 0.27 + self.look) % 1; lid = max(0.0, 1 - abs(phase - 0.5) / 0.022)   # a blink now and then
        eye = skia.Path(); eye.moveTo(-1050, 60); eye.cubicTo(-600, -560 + 560 * lid, 420, -620 + 620 * lid, 1080, -40); eye.cubicTo(560, 440 - 260 * lid, -480, 470 - 260 * lid, -1050, 60); eye.close()
        c.save(); c.clipPath(eye, True); c.drawRect(rect(-1200, -700, 1200, 700), paint((232, 222, 206), 1)); gx = 36 * math.sin(t * 0.9 + self.look * 6)
        c.drawCircle(gx, -40, 445, paint(tuple(v * 0.35 for v in rgb), 1)); p = skia.Paint(); p.setAntiAlias(True)
        p.setShader(skia.GradientShader.MakeRadial(skia.Point(gx, -40), 420, [skia.Color(*(int(min(255, v * 1.25)) for v in rgb)), skia.Color(*(int(v) for v in rgb)), skia.Color(*(int(v * 0.55) for v in rgb))], [0.35, 0.7, 1])); c.drawCircle(gx, -40, 418, p)
        for j in range(72):
            g = j * math.pi / 36 + 0.05 * math.sin(j * 7); r1, r2 = 185 + 20 * math.sin(j * 3), 380 + 24 * math.sin(j * 5)
            c.drawLine(gx + r1 * math.cos(g), -40 + r1 * math.sin(g), gx + r2 * math.cos(g), -40 + r2 * math.sin(g), paint(tuple(min(255, v * (1.4 if j % 2 else 0.6)) for v in rgb), 0.45, stroke=9))
        c.drawCircle(gx, -40, 170, paint((16, 12, 12), 1)); c.drawCircle(gx - 130, -180, 74, paint((255, 252, 244), 0.95)); c.drawCircle(gx + 120, 90, 32, paint((255, 252, 244), 0.5))
        c.drawRect(rect(-1200, -700, 1200, -330), paint((40, 24, 18), 0.45, blur=70)); c.restore()
        c.drawPath(eye, paint((52, 32, 26), 1, stroke=34)); crease = skia.Path(); crease.moveTo(-980, -240); crease.cubicTo(-520, -760, 460, -800, 1060, -300); c.drawPath(crease, paint((104, 70, 54), 0.9, stroke=26))
        brow = skia.Path(); brow.moveTo(-1080, -640); brow.cubicTo(-560, -1010, 440, -1010, 1150, -620); brow.cubicTo(440, -850, -520, -850, -1080, -640); brow.close(); c.drawPath(brow, paint((46, 34, 30), 1))
        for j in range(15):
            u = j / 14; ex, ey = -900 + 1850 * u, -40 - (390 * math.sin(math.pi * min(1, u * 1.02))) * (1 - lid) + 100 * lid
            c.drawLine(ex, ey, ex + (u - 0.5) * 230, ey - 120 * (1 - 1.6 * lid), paint((38, 26, 22), 1, stroke=18))
        c.restore()


class Kohni(Panel):
    """Drawn bent arm. sores: raw places by the elbow; marks: seconds at which each of the three pale marks appears."""

    def __init__(self, x, y, w, h, t_in, sores=False, marks=(), rot=0.4):
        super().__init__(x, y, w, h, t_in, rot)
        self.sores, self.marks = sores, marks

    def inside(self, c, res, t, a):
        W, H = self.w, self.h; k = min(W / 3400, H / 2700); rect = skia.Rect.MakeLTRB; skin = (172, 128, 98)
        c.drawRect(rect(-W / 2, -H / 2, W / 2, H / 2), paint((196, 184, 160), 1))
        for j in range(12): c.drawLine(-W / 2, -H / 2 + j * H / 11, W / 2, -H / 2 + j * H / 11, paint((120, 104, 80), 0.18, stroke=8))
        c.save(); c.scale(k, k); arm = skia.Path()
        arm.moveTo(-1250, -1350); arm.cubicTo(-1120, -700, -1010, -100, -900, 330); arm.cubicTo(-850, 640, -640, 790, -390, 720); arm.cubicTo(200, 560, 900, 330, 1420, 60)
        arm.lineTo(1310, -300); arm.cubicTo(760, -120, 260, -20, -90, 20); arm.cubicTo(-230, -120, -330, -720, -420, -1350); arm.close()
        c.drawPath(arm, paint((60, 40, 30), 0.35, stroke=80, blur=60)); c.drawPath(arm, paint(skin, 1)); c.save(); c.clipPath(arm, True)
        shade = skia.Path(); shade.moveTo(-1250, -1350); shade.cubicTo(-1120, -700, -1010, -100, -900, 330); shade.cubicTo(-850, 640, -640, 790, -390, 720); shade.cubicTo(200, 560, 900, 330, 1420, 60); c.drawPath(shade, paint((104, 70, 52), 0.55, stroke=330, blur=90)); c.restore()
        c.drawPath(arm, paint((74, 48, 36), 1, stroke=22)); fold = skia.Path(); fold.moveTo(-90, 20); fold.quadTo(-240, 90, -330, 230); c.drawPath(fold, paint((94, 62, 46), 0.9, stroke=20)); c.drawCircle(1430, -140, 200, paint(skin, 1)); c.drawCircle(1560, -190, 120, paint(skin, 1))
        if self.sores:
            for x, y, r in ((-640, 420, 130), (-420, 540, 95), (-690, 180, 80)):
                c.drawCircle(x, y, r * 1.5, paint((176, 84, 66), 0.5, blur=30)); c.drawOval(rect(x - r, y - 0.75 * r, x + r, y + 0.75 * r), paint((140, 52, 44), 1)); c.drawOval(rect(x - 0.5 * r, y - 0.4 * r, x + 0.4 * r, y + 0.3 * r), paint((188, 98, 80), 1))
        for (x, y, r), at in zip(((-640, 420, 120), (-400, 540, 90), (-690, 180, 78)), self.marks):
            u = ease_out_cubic(ramp(t, at, 0.35))
            if u > 0:
                c.drawOval(rect(x - r, y - 0.7 * r, x + r, y + 0.7 * r), paint((216, 184, 158), u)); c.drawOval(rect(x - r, y - 0.7 * r, x + r, y + 0.7 * r), paint((130, 92, 72), 0.8 * u, stroke=11)); c.drawCircle(x, y, 230 - 50 * u, paint((214, 32, 28), u, stroke=26))
        c.restore()
