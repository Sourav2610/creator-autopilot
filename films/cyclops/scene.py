"""USS Cyclops: a hand-directed evidence wall. Tall board, one camera, every hit on the spoken word."""
import skia
from kit import *  # noqa: F401,F403


def build_film(doc):
    L, E, res = doc.L, doc.E, doc.res()

    def W(i, word, nth=0):
        hits = [s for w, s, _ in doc.seg[i]['words'] if word in w]
        return hits[nth]

    film = Film(doc.duration, fps=30, look=LOOK)
    add = film.add

    def fit(text, size, room):
        return min(size, size * room / max(1, text_width(res, text, size, 'cond')))

    def tag(text, x, y, size, t, back=RED, room=4600, **kw):
        kw.setdefault('hit', 0.6)
        return add(BigText(text, x, y, fit(text, size, room), t, bar=back, bar_h=0.98, rgb=CREAM if back == RED else INK, shadow=False, grunge=False, **kw))

    def shot(t, x, y, zoom, rot=0.0, radius=None, strength=0.25):
        film.shot(t, x, y + 380 / zoom, zoom, rot, radius, strength)

    def pr(key, x, y, w, t, rot=0.0, label=None, rgb=RED, **kw):
        p = add(Print(key, x, y, w, rot=rot, t_in=t, label=label, label_t=t + 0.45, label_rgb=rgb, **kw))
        p.hh = w * doc.meta[key]['h'] / doc.meta[key]['w']
        return p

    A, B = -4700, 4900
    # 1. the ship itself, bow to stern
    ship = pr('ship', A, 0, 7600, -1, -0.6)
    lost = W(1, 'नहीं')
    shot(0, A - 2150, 500, 1.42, 1.2); shot(W(1, 'करीब') - 0.1, A + 700, 300, 1.2, 0.2)
    tag('करीब 300 लोग', A + 500, -1100, 900, W(1, '300') - 0.1, room=3000, t_out=lost - 0.2)
    shot(W(1, 'निकला'), A, 100, 0.78, -0.6); shot(lost, A, 100, 0.66, -0.8)
    add(Seal('लापता', A, 250, size=1250, rot=-9, t_in=lost + 0.1, t_out=L(2) + 0.2))
    # 2. its name
    tag('USS CYCLOPS', A, -3150, 1250, W(2, 'यूएसएस') - 0.1, HILITE, 6600)
    shot(L(2) + 0.6, A, -900, 0.6, 0.3); shot(E(2), A, -900, 0.66, 0.8)
    # 3. the map: Brazil, the war, the cargo
    data = doc.map('atl'); a, b, c, d = data['frame']; K = 8200 / (c - a)
    sheet = add(GeoMap(data, K, origin=(B - (a + c) / 2 * K, 2300 - (b + d) / 2 * K), t_in=-1))
    add(RegionFill(sheet, ['Brazil'], RUST, W(3, 'ब्राज़ील') - 0.1)); add(RegionFill(sheet, ['United States of America'], (92, 116, 104), W(5, 'बाल्टीमोर') - 0.1))
    bra, bar, bal = (sheet.place(n) for n in ('Brazil', 'Barbados', 'Baltimore'))
    shot(L(3) + 0.75, B, 2300, 0.47, -0.5, strength=0.12)
    tag('फ़रवरी 1918', B, -1500, 900, W(3, '1918') - 0.35, HILITE, t_out=W(3, 'निकला'))
    add(XMarker(*bra, 'ब्राज़ील', t_in=W(3, 'ब्राज़ील'), side='left', size=3.4, label_size=170))
    shot(W(3, 'युद्ध') + 0.2, B, 2300, 0.5, 0.2, strength=0.12); shot(W(3, 'निकला') + 0.2, bra[0] - 1000, bra[1] - 900, 0.92, 0.6)
    add(Counter(bra[0] - 1000, bra[1] - 2300, 1100, 10000, W(3, '10'), dur=0.7, caption='टन अयस्क', t_out=L(4) + 0.5))
    shot(E(3), bra[0] - 1000, bra[1] - 1050, 1.0, 0.2)
    # 4. one engine already broken
    pr('loc', A, 6300, 6400, L(4) - 0.4, 0.9)
    fx, fy = A + (0.805 - 0.5) * 6400, 6300 + 80
    shot(L(4) + 0.6, A + 600, 6300, 0.85, -0.4); add(ring(fx, fy, 1500, 1900, W(4, 'इंजन')))
    tag('एक इंजन ख़राब', fx - 450, 8400, 640, W(4, 'टूट') - 0.1, room=2500); shot(W(4, 'टूट'), fx - 450, 6900, 1.15, -1.2)
    # 5-6. Barbados, then nowhere
    p1 = skia.Path(); p1.moveTo(*bra); p1.quadTo(bra[0] + 250, bra[1] - 2300, *bar)
    leg = skia.Path(); leg.moveTo(*bar); leg.quadTo(bar[0] + 700, (bar[1] + bal[1]) / 2, *bal)
    r1 = add(Route(bra, bar, W(5, 'रास्ते') + 0.1, dur=1.2, width=40)); r1.p = p1; r1.box = p1.getBounds().makeOutset(400, 400)
    shot(W(5, 'में') + 0.35, (bra[0] + bar[0]) / 2, (bra[1] + bar[1]) / 2, 0.75, 0.4, strength=0.15)
    add(XMarker(*bar, 'बारबाडोस', t_in=W(5, 'बारबाडोस') - 0.1, side='left', size=3.0, label_size=170))
    shot(W(5, 'रुका'), bar[0], bar[1] - 200, 1.0, -0.4)
    tag('4 मार्च', bar[0], bar[1] - 1150, 700, W(5, 'मार्च') - 0.1, HILITE, 2600, t_out=E(5))
    add(Dashes(leg, W(5, 'वहाँ'), 1.2)); add(XMarker(*bal, 'बाल्टीमोर', t_in=W(5, 'बाल्टीमोर'), side='right', size=3.0, label_size=170))
    gone = W(6, 'ग़ायब')
    half = partial_path(leg, 0.62); add(MapShip(half, W(5, 'वहाँ'), gone + 0.1, gone))
    pm = skia.PathMeasure(half, False); spot = pm.getPosTan(pm.getLength())[0]
    shot(W(5, 'लिए'), bar[0] - 200, (bar[1] + bal[1]) / 2, 0.68, 0.5, strength=0.15); shot(gone, spot.x(), spot.y(), 1.25, 1.0, radius=900, strength=0.6)
    shot(L(7) - 0.15, spot.x(), spot.y(), 1.4, 1.4, radius=700, strength=0.8)
    film.cue('boom', gone + 0.25, 0.9)
    tag('?', spot.x(), spot.y() + 350, 1100, gone + 0.55, hit=0.0)
    # 7. no ship, no wreck, not one person
    c1 = pr('crew1', B - 1600, 13700, 2900, W(7, 'इंसान') - 0.85, -1.5)
    c2 = pr('crew2', B + 1700, 13900, 2850, W(7, 'इंसान') - 0.6, 1.4)
    pr('card1', B, 16950, 3700, W(7, 'इंसान') - 0.2, -0.6, paper=True)
    for k, (word, at) in enumerate((('जहाज़', W(7, 'जहाज़')), ('मलबा', W(7, 'मलबा')), ('इंसान', W(7, 'इंसान')))):
        y = 8300 + 1050 * k
        add(BigText(word, B, y, 900, at - 0.12, rgb=CREAM, grunge=False, hit=0.5)); add(PenMark('strike', B, y - 280, 2700, 160, t_in=at + 0.18, dur=0.2, width=110, rgb=RED))
    shot(L(7) + 0.35, B, 9100, 0.95, -0.3); shot(W(7, 'मलबा') + 0.5, B, 9300, 0.98, 0.3); shot(E(7) + 0.1, B, 13900, 0.6, 0.5); shot(L(8) - 0.05, B, 14100, 0.63, 0.7)
    # 8. the submarine
    u = pr('uboat', A, 13300, 6200, L(8) - 0.3, 0.7, 'जर्मन पनडुब्बी, फ़ाइल फ़ोटो', GREY)
    shot(W(8, 'जर्मन'), A - 300, 13000, 0.85, -0.6); shot(W(8, 'लेकिन'), A + 200, 13100, 0.95, 0.3)
    add(Seal('हमने नहीं देखा', A, 12700, size=620, rot=-7, t_in=W(8, 'हमने'))); shot(E(8), A, 13000, 0.72, 0.8)
    # 9. the captain
    doc9 = add(PaperDoc(B, 21800, 4400, 5200, rot=-1.2, t_in=L(9) - 0.2, rows=5, row_start=0.76, seed=9,
                        header=(('कप्तान की जाँच', 430, 'cond'), ('WORLEY', 780, 'cond'), ('असली नाम', 300, 'cond'), ('WICHMANN', 640, 'cond'))))
    shot(W(9, 'कप्तान') + 0.1, B, 21000, 0.8, 0.6); shot(W(9, 'वो'), B, 21000, 0.88, 0.1)
    tag('जन्म: जर्मनी', B, 24000, 640, W(9, 'जर्मनी') - 0.1, HILITE, 3600)
    add(ring(B, 22230, 3300, 1000, W(9, 'नाम'))); shot(W(9, 'बदल'), B, 21200, 1.02, -0.8); shot(E(9), B, 21200, 1.06, -1.0)
    # 10. the real drawings
    pr('body', A, 19600, 6200, L(10) - 0.4, -0.8, '1910 के असली नक्शे'); pr('cover', A, 24000, 4600, L(10) - 0.2, 1.0)
    shot(W(10, 'सुराग'), A, 19800, 0.78, -0.5); shot(W(10, 'इसी') - 0.2, A, 20200, 0.7, 0.4)
    add(ring(A + 420, 23950, 1650, 480, W(10, 'जहाज़'))); shot(W(10, 'असली', 1), A + 100, 24000, 1.15, 0.6); shot(E(10), A + 150, 24000, 1.22, 0.8)
    # 11. too heavy, then the storm
    s0 = L(11) - 0.4
    add(Storm(A, 31500, 5600, 7800, s0, W(11, 'तूफ़ान') + 0.2, [W(11, 'वज़न'), W(11, 'भयंकर') + 0.35, W(11, 'तूफ़ान') + 0.15, W(11, 'उठा') + 0.2]))
    tag('चित्रण', A + 1900, 35000, 330, s0 + 0.3, GREY if False else RED, 1300, hit=0.0)
    shot(L(11) + 0.45, A, 31300, 0.78, -1.0, strength=0.05); shot(W(11, 'लदा'), A, 31500, 0.95, 0.8, strength=0.05)
    tag('हद से ज़्यादा वज़न', A, 29000, 560, W(11, 'हद') - 0.1, HILITE, 3300, t_out=W(11, 'मार्च') + 0.3)
    for q in (W(11, 'वज़न'), W(11, 'भयंकर') + 0.35, W(11, 'उठा') + 0.1):
        film.cue('boom', q + 0.1, 0.8)
    wt = W(11, 'रास्ते')
    pr('weather', B, 29600, 5000, W(11, 'मार्च') - 0.9, 0.8, 'मौसम विभाग का नक्शा, 1929'); wh = 5000 * 638 / 531
    px, py = B + (182 / 247 - 0.5) * 5000, 29600 + (158 / 297 - 0.5) * wh
    shot(W(11, 'मार्च') + 0.25, B, 29600, 0.68, -0.3); add(ring(px, py, 1350, 620, wt)); shot(wt + 0.25, px - 100, py - 200, 1.25, 0.8)
    shot(W(11, 'भयंकर') - 0.15, px - 250, py - 400, 1.3, 1.0)
    shot(W(11, 'भयंकर') + 0.45, A + 100, 31300, 0.82, -1.4, strength=0.05); shot(L(12) - 0.1, A, 31500, 0.95, 1.2, strength=0.05)
    # 12. the sister ships
    pr('proteus', B, 35800, 6000, L(12) - 0.3, -0.9, 'PROTEUS'); pr('nereus', B, 41300, 5600, W(12, 'दो') - 0.2, 0.9, 'NEREUS')
    shot(W(12, 'डरावनी'), B, 35700, 0.95, 0.7); shot(W(12, 'बात') - 0.05, B, 35800, 0.9, 0.4); tag('1941', A, 38500, 2300, W(12, '1941') - 0.15, room=4600)
    shot(W(12, '1941') + 0.05, A, 38000, 0.8, -0.4); shot(W(12, 'इसके') - 0.1, A, 38000, 0.88, 0.2); shot(W(12, 'दो') + 0.25, B, 38600, 0.5, 0.2)
    shot(W(12, 'प्रोटियस') + 0.15, B, 35800, 0.8, -0.5); shot(W(12, 'नेरियस') + 0.15, B, 41200, 0.85, 0.5)
    g = W(12, 'ग़ायब')
    add(Seal('ग़ायब', B, 35800, size=1000, rot=-9, t_in=g - 0.1)); add(Seal('ग़ायब', B, 41200, size=1000, rot=7, t_in=g + 0.15)); shot(g, B, 38600, 0.46, 0.0)
    shot(E(12), B, 38600, 0.45, -0.3)
    # 13-14. the whole wall
    links = [((A + 3700, -2300), (B - 4000, -2500), L(3)), ((B - 4000, 6900), (A, 4300), L(4)), ((A + 3000, 8300), (B - 1600, 11600), W(7, 'इंसान')),
             ((B - 3000, 16500), (A, 11200), L(8)), ((A + 2900, 15600), (B, 19350), L(9)), ((B - 2100, 24300), (A + 2900, 18000), L(10)),
             ((A + 2700, 35000), (B - 2900, 33600), L(12))]
    for p, q, t in links:
        add(StringLine(p, q, t_in=t - 0.4, dur=0.7, sag=0.04, width=40, persist=True, sfx=False, z=5))
    mx, my, z = 200, 19800, 0.152
    film.shot(L(13) + 1.0, mx, my, z, 0, 90000, 0.02); film.shot(film.duration, mx, my, z * 1.09, 0, 90000, 0.02)
    room = 3150 / z
    add(BigText('आज तक नहीं मिला', mx, my - 700 / z, fit('आज तक नहीं मिला', 560 / z, room), W(13, 'आज') - 0.1, bar=RED, bar_h=0.98, rgb=CREAM, shadow=False, grunge=False, z=90, hit=0.9))
    add(BigText('तूफ़ान... या कुछ और?', mx, my + 100 / z, fit('तूफ़ान... या कुछ और?', 420 / z, room), W(14, 'तूफ़ान') - 0.1, bar=HILITE, bar_h=0.98, rgb=INK, shadow=False, grunge=False, z=90, hit=0.5))
    film.fade_in, film.fade_out = 0.0, 0.4
    return film
