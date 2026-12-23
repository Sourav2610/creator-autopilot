"""Hindi for the evidence-wall engine: it draws text letter by letter, which breaks Devanagari (matras and
conjuncts fall apart). This shapes whole words with HarfBuzz instead, and times words by their Hindi letters."""
import pathlib
import re

import engine
import skia
import uharfbuzz as hb

_FONTS = {}


def _shape(res, text, size, role):
    path = pathlib.Path(res.fonts_dir) / f'{role}.ttf'
    if path not in _FONTS:
        face = hb.Face(hb.Blob.from_file_path(str(path)))
        _FONTS[path] = hb.Font(face), face.upem
    font, upem = _FONTS[path]
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    k, x, out = size / upem, 0.0, []
    for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions):
        out.append((info.codepoint, info.cluster, x + pos.x_offset * k, -pos.y_offset * k))
        x += pos.x_advance * k
    return out, x


def text_width(res, text, size, font='serif', track=0.0):
    return _shape(res, text, size, font)[1]


def draw_text(c, res, text, x, y, size, font='serif', rgb=engine.CREAM, a=1.0, track=0.0, align='left', reveal=None):
    # Letter spacing is ignored on purpose: it would cut the line that joins Hindi letters.
    glyphs, total = _shape(res, text, size, font)
    left = x - total / 2 if align == 'center' else x - total if align == 'right' else x
    shown = [g for g in glyphs if reveal is None or g[1] < int(reveal)]
    if shown:
        builder = skia.TextBlobBuilder()
        builder.allocRunPos(res.font(font, size), [g[0] for g in shown], [skia.Point(g[2], g[3]) for g in shown])
        c.drawTextBlob(builder.make(), left, y, engine.paint(rgb, a))
    return total


def _letters(text):
    return len(re.sub(r'[\s।,.!?-]', '', text))


def word_time(self, line, word, nth=0):
    spoken, index = self.seg[line]['vo'], -1
    for _ in range(nth + 1):
        index = spoken.find(word, index + 1)
        if index < 0:
            raise ValueError(f'{word!r} is not in line {line}: {spoken!r}')
    return self.L(line) + (self.E(line) - self.L(line)) * _letters(spoken[:index]) / max(1, _letters(spoken)) + 0.04


engine.draw_text, engine.text_width, engine.Doc.W = draw_text, text_width, word_time
