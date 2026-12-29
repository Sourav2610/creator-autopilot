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
