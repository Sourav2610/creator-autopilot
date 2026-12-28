"""Bhawal Sannyasi, part 1: the ascetic by the river, the family of Bhawal, and a prince cremated twelve years before."""
from wide import *  # noqa: F401,F403


def build_film(doc):
    w = WideWall(doc)
    W, L, E, shot, tag, pr, add, cell = w.W, w.L, w.E, w.shot, w.tag, w.pr, w.add, w.cell
    # 1. the man who had to prove he was alive: his face on the left, his plaint on the right
    x, y = cell(0, 0)
    pr('claimant', x - 2350, y, 3300, -1, -1.2, paper=True); pr('plaint', x + 1850, y - 250, 4500, -1, 0.8, 'अदालत में उसका दावा, 1930', GREY)
    shot(0, x - 2300, y - 900, 1.0, 0.8); shot(W(1, 'को') - 0.1, x - 2200, y - 700, 0.9, 0.4)
    shot(W(1, 'साबित'), x + 1300, y - 200, 0.62, -0.2); shot(W(1, 'मरा'), x - 100, y, 0.46, -0.4)
    w.seal('मृत घोषित, 1909', x - 1800, y + 1300, 720, -5, W(1, 'मरा') - 0.05, t_out=L(2) + 0.3); shot(E(1) + 0.1, x - 100, y, 0.475, -0.6)
    # 2. the widow's answer, in the words of the court paper
    x, y = cell(1, 0)
    p = pr('widow', x, y + 150, 7700, L(2) - 0.5, -0.5)
    shot(L(2) + 0.6, x, y - 150, 0.47, 0.3); tag('बिभावती देवी', x - 1500, y - 1010, 780, W(2, 'महिला') - 0.1, HILITE, 5000, t_out=W(2, 'उनका') - 0.2)
    tag('अदालत में लिखित जवाब', x + 1850, y - 1010, 400, W(2, 'पत्नी') - 0.1, GREY, 3000, t_out=W(2, 'उनका') - 0.2)
    mark = lambda fx, fy, fw, t: add(PenMark('highlight', *doc.on(p, fx, fy), fw * 7700, 0, t_in=t, dur=0.5, width=270, rot=0.6))
    shot(W(2, 'उनका'), x - 150, y - 100, 0.49, 0.0); mark(0.21, 0.36, 0.40, W(2, 'पति') - 0.1)
    shot(W(2, 'चिता'), x - 1300, y + 50, 0.72, -0.3)
    shot(W(2, 'ये'), x + 1000, y + 450, 0.62, -0.2); mark(0.755, 0.865, 0.17, W(2, 'आदमी') - 0.1)
    w.seal('ढोंगी', x + 1900, y + 1330, 640, -4, W(2, 'ढोंगी') - 0.05); shot(E(2) + 0.1, x + 900, y + 450, 0.6, 0.1)
    # 3. sixteen years, three cities: land only on the map, no country lines
    x, y = cell(2, 0)
    sheet = w.geo('journey', x, y, 8900); sheet.look = dict(sheet.look, relief=0.07, land=(196, 178, 146), border=(120, 96, 66)); dh, ca, lo = (sheet.place(n) for n in ('Dhaka', 'Calcutta', 'London'))
    shot(L(3) + 0.5, x, y, 0.44, -0.3, strength=0.1)
    tag('16 साल का मुक़दमा', x + 1650, y - 1300, 540, W(3, '16') - 0.1, room=4600)
    add(XMarker(*dh, None, t_in=W(3, 'ढाका') - 0.1, size=2.6)); tag('ढाका', dh[0] + 60, dh[1] - 420, 330, W(3, 'ढाका') - 0.1, HILITE, 900); shot(W(3, 'ढाका') + 0.15, x + 700, y + 100, 0.5, 0.3, strength=0.1)
    add(Route(dh, ca, W(3, 'से'), dur=0.5, width=34)); add(XMarker(*ca, None, t_in=W(3, 'कलकत्ता') - 0.1, size=2.6)); tag('कलकत्ता', ca[0] - 820, ca[1] + 60, 330, W(3, 'कलकत्ता') - 0.1, HILITE, 1200)
    add(Route(ca, lo, W(3, 'और'), dur=1.2, width=34, bend=0.18)); add(XMarker(*lo, None, t_in=W(3, 'लंदन') - 0.1, size=2.6)); tag('लंदन', lo[0] + 780, lo[1] + 130, 480, W(3, 'लंदन') - 0.1, HILITE, 1500)
    shot(W(3, 'लंदन'), x - 100, y - 100, 0.44, 0.0, strength=0.1); shot(E(3) + 0.1, x - 60, y - 150, 0.455, 0.2, strength=0.1)
    # 4. the ascetic by the river (drawn)
    gx, gy = cell(3, 0)
    day = W(8, 'दिन')
    add(Ghat(gx, gy, 9000, 4900, L(4) - 0.4, [(L(4), 0.75), (L(5), 0.75), (L(7) - 0.6, 0.15), (W(7, 'जलती'), 0.35), (day, 0.0), (W(8, 'रात') + 0.1, 1.0), (W(8, 'उसी'), 0.1), (E(8) + 0.2, 0.95), (L(10), 0.5)],
             walk=L(10) - 0.3, stop=W(10, 'रुक')))
    tag('चित्रण', gx + 2750, gy - 1000, 230, L(4), GREY, 1200, hit=0.0)
    shot(L(4) + 0.4, gx, gy + 100, 0.45, 0.4, strength=0.08); shot(W(4, 'किनारे'), gx, gy + 200, 0.5, 0.1, strength=0.08); shot(W(4, 'साधु'), gx + 50, gy + 50, 0.57, -0.3, strength=0.1); shot(E(4) + 0.5, gx + 100, gy, 0.6, -0.4, strength=0.1)
    # 5. Dhaka, 1921
    x, y = cell(3, 1)
    n5 = pr('dhaka', x, y, 8300, L(5) - 0.5, 0.5)
    shot(L(5) + 0.45, x, y, 0.45, -0.3); tag('ढाका, 1921', x, y + 700, 1300, W(5, '1921') - 0.25, HILITE, 7000); tag('नॉर्थब्रुक हॉल, 1904', x - 2900, y - 1350, 270, L(5) + 0.3, GREY, 2800, hit=0.0)
    shot(E(5) + 0.2, x, y + 50, 0.5, 0.1)
    # 6. the road on the river
    x, y = cell(2, 1)
    n6 = pr('ruplal', x - 1500, y - 50, 5500, L(6) - 0.4, -0.7); w.note(n6, 'बूढ़ी गंगा का किनारा, 1875', L(6) + 0.2).t_out = W(6, 'सड़क') - 0.4; pr('buckland', x + 3050, y - 1100, 3000, W(6, 'सड़क') - 0.1, 1.2, '1880', GREY)
    shot(W(6, 'गंगा'), x - 1500, y - 200, 0.6, 0.3); shot(W(6, 'सड़क'), x + 100, y - 200, 0.48, 0.0)
    tag('बकलैंड बाँध', x + 2900, y + 500, 760, W(6, 'बकलैंड') - 0.1, HILITE, 3100); tag('सुबह-शाम की सैर', x + 2900, y + 1350, 480, W(6, 'सुबह') - 0.1, room=3000)
    shot(W(6, 'बकलैंड') + 0.2, x + 1400, y - 100, 0.6, -0.4); shot(E(6), x + 1200, y, 0.56, -0.6)
    # 7. ash, matted hair, fire
    shot(L(7) + 0.75, gx, gy + 150, 0.47, 0.3, strength=0.08); shot(W(7, 'साधु'), gx, gy + 400, 0.62, 0.0, strength=0.08)
    sx, sy = gx + 0.045 * 9000, gy + 0.375 * 4900
    tag('राख', sx + 1900, sy - 1150, 600, W(7, 'राख') - 0.1, HILITE, 1800, t_out=L(8))
    shot(W(7, 'बदन'), sx + 350, sy - 1780, 0.58, -0.2, strength=0.1)
    tag('लंबी जटाएँ', sx + 1900, sy - 2150, 560, W(7, 'लंबी') - 0.1, HILITE, 2300, t_out=L(8))
    tag('धूनी', gx - 0.105 * 9000 - 1100, sy - 700, 620, W(7, 'धूनी') - 0.1, room=1800, t_out=L(8)); shot(W(7, 'जलती'), sx - 250, sy - 1750, 0.57, 0.2, strength=0.1)
    # 8. day and night in the same place
    shot(day, gx - 100, gy, 0.45, 0.0, strength=0.05); shot(E(8), gx, gy + 100, 0.5, 0.4, strength=0.05)
    # 9. no name
    shot(W(9, 'तुम'), sx - 50, sy - 1800, 0.57, 0.1, strength=0.12)
    tag('तुम कौन हो?', sx - 1850, sy - 2250, 520, W(9, 'तुम') - 0.1, CREAM, 2400, t_out=L(10) - 0.1); tag('नाम: नहीं बताया', sx + 1950, sy - 1150, 480, W(9, 'नाम') - 0.1, room=2400, t_out=L(10) - 0.1)
    shot(E(9) + 0.1, sx + 50, sy - 1800, 0.58, -0.2, strength=0.12)
    # 10. people stop; the face looks familiar
    shot(W(10, 'लोग'), gx, gy + 150, 0.46, 0.2, strength=0.05); shot(W(10, 'थे'), gx, gy + 200, 0.49, 0.0, strength=0.05)
    x, y = cell(1, 1)
    pr('claimant_face', x - 2300, y - 150, 3300, W(10, 'उन्हें') - 0.6, -1.0, paper=True); tag('साधु', x - 2300, y + 1180, 560, W(10, 'चेहरा') - 0.1, HILITE, 2600)
    shot(W(10, 'चेहरा') + 0.3, x - 1900, y - 200, 0.62, 0.5); shot(E(10) + 0.2, x - 1700, y - 150, 0.6, 0.2)
    # 11. the whisper
    pr('kumar', x + 2250, y - 250, 3600, W(11, 'फुसफुसाहट') - 0.2, 1.0, pin=False); w.string((x - 700, y - 700), (x + 550, y - 900), W(11, 'फैली'))
    shot(W(11, 'फुसफुसाहट') + 0.3, x, y - 50, 0.46, 0.0); tag('मँझले कुमार?', x + 2250, y + 1330, 700, W(11, 'मँझले') - 0.1, room=3900); shot(E(11) + 0.3, x + 50, y - 50, 0.48, -0.4)
    # 12. Bhawal
    x, y = cell(0, 1)
    m = pr('bengal', x - 2050, y - 100, 4300, L(12) - 0.3, -0.8); w.note(m, 'नक्शा, 1907-09', L(12) + 0.1); r = pr('rajbari', x + 2350, y - 550, 3700, W(12, 'ज़मींदारी') - 0.6, 1.0); w.note(r, 'भवाल राजबाड़ी, 2007', W(12, 'ज़मींदारी') - 0.2, 210)
    spot = doc.on(m, 0.375, 0.47); add(ring(*spot, 1150, 850, W(12, 'भवाल'))); shot(W(12, 'भवाल') + 0.4, spot[0] + 500, spot[1], 0.85, 0.4)
    shot(W(12, 'ज़मींदारी'), x, y - 100, 0.44, -0.2); tag('पूर्वी बंगाल में दूसरी सबसे बड़ी', x + 2080, y + 1350, 480, W(12, 'दूसरी') - 0.2, HILITE, 3650); shot(E(12) + 0.1, x, y - 50, 0.45, 0.2)
    # 13. the rent
    x, y = cell(0, 2)
    add(PaperDoc(x, y, 7400, 3900, rot=-0.6, t_in=L(13) - 0.4, rows=4, row_start=0.76, seed=8, header=(('भवाल का सालाना लगान, 1931', 460, 'cond'),)))
    shot(L(13) + 0.6, x, y - 1150, 0.72, 0.4); shot(W(13, 'इसका'), x, y - 1050, 0.7, 0.3); shot(W(13, 'करीब') + 0.1, x, y - 150, 0.52, 0.1); tag('6,48,353 रुपये', x, y + 420, 1250, W(13, 'करीब') - 0.1, room=6500); shot(E(13) + 0.1, x, y - 100, 0.545, -0.2)
    # 14-15. the family tree
    x, y = cell(1, 2)
    top, low = y - 1450, y + 750
    w.node('राजा राजेंद्र नारायण रॉय', x, top, 640, L(14), HILITE); tag('मौत: 1901', x, top + 780, 420, W(14, '1901') - 0.1, room=3000)
    names = ('बड़े कुमार', 'मँझले कुमार', 'छोटे कुमार', 'इंदुमयी', 'ज्योतिर्मयी', 'तारिनमयी')
    for k, name in enumerate(names):
        at = W(14, 'तीन') + 0.12 * k if k < 3 else W(14, 'तीन', 1) + 0.12 * (k - 3)
        nx = x + (k - 2.5) * 1390
        w.line((nx, y - 180), (nx, low - 420), at - 0.1, dur=0.25); w.node(name, nx, low, w.fit(name, 330, 1120), at, CREAM if k < 3 else GREY)
    w.line((x, top + 900), (x, y - 180), W(14, 'पीछे') - 0.1, dur=0.3); w.line((x - 3475, y - 180), (x + 3475, y - 180), W(14, 'पीछे') + 0.1, dur=0.5)
    shot(L(14) + 0.5, x, top + 50, 0.66, 0.3); shot(W(14, 'हो'), x, top + 250, 0.64, 0.1); shot(W(14, 'पीछे'), x, y - 350, 0.44, 0.0); shot(E(14), x, y - 250, 0.45, -0.2)
    tag('3 बेटे', x - 2085, low + 780, 460, W(14, 'बेटे'), HILITE, 1500, t_out=L(15) - 0.1); tag('3 बेटियाँ', x + 2085, low + 780, 460, W(14, 'बेटियाँ') - 0.1, HILITE, 1800, t_out=L(15) - 0.1)
    kx = x - 1.5 * 1390
    add(ring(kx, low - 110, 1420, 700, W(15, 'दूसरे'))); shot(W(15, 'बेटे'), kx + 600, y + 800, 0.67, -0.4)
    tag('रमेंद्र नारायण रॉय', kx + 900, low + 800, 560, W(15, 'रमेंद्र') - 0.1, HILITE, 4300); shot(W(15, 'घर'), kx + 600, y + 900, 0.675, 0.0)
    tag('मेजो कुमार = मँझले कुमार', kx + 900, low + 1320, 380, W(15, 'मेजो') - 0.1, room=4300); shot(E(15) + 0.1, kx + 600, y + 920, 0.685, 0.3)
    # 16. the marriage and the third
    x, y = cell(2, 2)
    w.node('रमेंद्र नारायण रॉय', x - 2050, y - 1350, 480, L(16) - 0.1); w.node('बिभावती देवी', x + 2150, y - 1350, 480, W(16, 'बिभावती') - 0.1)
    w.line((x - 350, y - 1520), (x + 900, y - 1520), W(16, 'शादी'), dur=0.4); tag('1902', x + 200, y - 1750, 420, W(16, '1902') + 0.2, HILITE, 1500)
    shot(L(16) + 0.6, x - 150, y - 1400, 0.52, 0.3); shot(W(16, 'देवी'), x - 50, y - 1350, 0.54, 0.0)
    third = W(16, 'तिहाई')
    add(Thirds(x, y + 550, 7600, 1700, W(16, 'माँ'), third - 0.1)); tag('भवाल की जायदाद', x, y - 600, 380, W(16, 'जायदाद') - 0.1, room=4000)
    shot(W(16, 'जायदाद'), x, y - 200, 0.46, -0.3); shot(E(16) + 0.1, x, y - 250, 0.475, 0.0)
    # 17. beggar or master
    x, y = cell(3, 2)
    add(Ghat(x - 2350, y - 150, 4300, 3500, L(17) - 0.4, [(L(17), 0.7), (E(17), 0.7)], rot=-0.7)); pr('rajbari', x + 2350, y - 250, 4100, W(17, 'मँझला') - 0.3, 0.9); tag('चित्रण', x - 3400, y - 1350, 230, L(17), GREY, 1200, hit=0.0)
    shot(L(17) + 0.6, x - 2100, y - 100, 0.68, 0.4); shot(W(17, 'मँझला') + 0.2, x, y - 50, 0.46, 0.0)
    b = W(17, 'भिखारी'); tag('भिखारी', x - 2350, y + 1350, 700, b - 0.1, GREY, 3000); add(PenMark('strike', x - 2350, y + 1130, 2700, 150, t_in=W(17, 'नहीं'), dur=0.2, width=100, rgb=RED, z=75))
    tag('1/3 का मालिक', x + 2150, y + 1350, 660, W(17, 'तिहाई') - 0.1, HILITE, 4000); shot(W(17, 'रियासत'), x + 50, y, 0.45, -0.2); shot(E(17) + 0.2, x + 100, y, 0.465, -0.3)
    # 18-19. the one difficulty: twelve years
    x, y = cell(3, 3)
    shot(L(18) + 0.55, x, y, 0.62, 0.0, 1500, 0.55); shot(E(18), x, y, 0.65, 0.0, 1500, 0.55); film_t = W(19, 'मँझले')
    tag('एक दिक़्क़त', x, y + 250, 1000, W(18, 'एक') - 0.1, room=4200, t_out=E(18) + 0.1)
    pr('kumar', x - 2850, y - 700, 2700, film_t - 0.3, -1.0, pin=False); pr('claimant_face', x + 2850, y - 700, 2500, W(19, 'साल') - 0.3, 1.0, paper=True)
    w.line((x - 3000, y + 1150), (x + 3000, y + 1150), film_t + 0.1, HILITE, W(19, 'साल') - film_t)
    tag('1909', x - 3000, y + 1300, 560, film_t, HILITE, 1600); tag('1921', x + 3000, y + 1300, 560, W(19, 'साल'), HILITE, 1600)
    w.seal('मृत', x - 3000, y - 300, 760, -8, W(19, 'मरे') - 0.05); shot(film_t + 0.4, x - 1700, y - 250, 0.52, 0.3)
    tag('12 साल', x, y + 300, 1050, W(19, '12') - 0.1, room=3400); shot(W(19, '12') + 0.35, x, y - 200, 0.44, 0.0); shot(E(19) + 0.2, x, y - 200, 0.46, -0.2)
    # 20. Darjeeling: the bier, the pyre, the paper
    x, y = cell(2, 3)
    d = pr('darj', x - 1900, y - 50, 5000, L(20) - 0.4, -0.7); w.note(d, 'दार्जिलिंग, 1912', L(20) + 0.2); f = pr('pyre', x + 2700, y - 50, 3500, W(20, 'चिता') - 0.4, 1.0); tag('पुरानी फ़ाइल फ़ोटो', f.x, f.y - f.hh / 2 - 200, 270, W(20, 'चिता'), GREY, 3000, hit=0.0)
    shot(W(20, 'दार्जिलिंग') + 0.5, x - 1800, y - 200, 0.64, 0.4); shot(W(20, 'निकली'), x - 1500, y - 200, 0.6, 0.1); shot(W(20, 'चिता') + 0.25, x + 2300, y - 250, 0.6, -0.3)
    x, y = cell(1, 3)
    s = pr('sworn', x, y + 150, 5600, W(20, 'और') - 0.5, 0.6)
    top = y + 150 - s.hh / 2
    shot(W(20, 'सर्जन'), x + 300, top + 1500, 0.62, 0.3); at = doc.on(s, 0.45, 0.36)
    add(PenMark('highlight', *doc.on(s, 0.45, 0.356), 4100, 0, t_in=W(20, 'मौत') - 0.1, dur=0.5, width=270, rot=1.5)); shot(W(20, 'मौत') + 0.3, at[0] + 200, at[1], 0.85, -0.5)
    add(ring(*doc.on(s, 0.608, 0.853), 1900, 420, W(20, 'लिखा') - 0.2)); shot(W(20, 'लिखा') + 0.35, x + 550, top + 3900, 0.72, 0.0); shot(E(20) + 0.2, x + 550, top + 3950, 0.75, 0.1)
    # 21. the question, over the whole wall
    x, y = cell(0, 3)
    pr('claimant', x + 2300, y, 2900, L(21) - 0.4, 1.0, paper=True); pr('kumar', x - 2300, y - 100, 3800, L(21) - 0.5, -0.8, pin=False)
    shot(L(21) + 0.6, x, y - 100, 0.44, 0.3); tag('=', x + 225, y + 250, 1300, W(21, 'कुमार') - 0.1, HILITE, 1500, t_out=W(21, 'साधु') - 0.1); tag('?', x + 225, y + 250, 1400, W(21, 'साधु') - 0.05, room=1000, z=80); shot(W(21, 'है'), x, y - 100, 0.46, 0.0)
    q = W(21, 'दार्जिलिंग', 0); z = 0.104
    w.film.shot(q + 0.9, 0, 0, z, 0, 90000, 0.5); w.film.shot(w.film.duration, 0, 0, z * 1.07, 0, 90000, 0.5)
    add(BigText('दार्जिलिंग, 8 मई 1909', 0, -900 / z * 0.35, w.fit('दार्जिलिंग, 8 मई 1909', 400 / z, 3000 / z), q + 0.35, bar=HILITE, bar_h=1.0, rgb=INK, shadow=False, grunge=False, z=90, hit=0.5))
    add(BigText('हुआ क्या था?', 0, 330 / z, w.fit('हुआ क्या था?', 520 / z, 3000 / z), W(21, 'हुआ') - 0.1, bar=RED, bar_h=1.0, rgb=CREAM, shadow=False, grunge=False, z=90, hit=0.9))
    for (c1, r1), (c2, r2), t in (((0, 0), (1, 0), L(2)), ((1, 0), (2, 0), L(3)), ((3, 0), (3, 1), L(5)), ((1, 1), (0, 1), L(12)), ((0, 2), (1, 2), L(14)), ((1, 2), (2, 2), L(16)), ((3, 2), (3, 3), L(19)), ((2, 3), (1, 3), W(20, 'और'))):
        (x1, y1), (x2, y2) = cell(c1, r1), cell(c2, r2)
        w.string((x1 + (3900 if x2 > x1 else -3900 if x2 < x1 else 1500), y1 + (2300 if y2 > y1 else -1900)), (x2 - (3900 if x2 > x1 else -3900 if x2 < x1 else -1500), y2 - (2300 if y2 > y1 else 1900)), t - 0.3)
    return w.film
