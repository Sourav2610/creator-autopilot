"""Motion graphics for the long films with HyperFrames (HeyGen, Apache-2.0): HTML + GSAP rendered to MP4 by
headless Chrome. Three looks, matching the film cards: a chapter card, a timeline of years, and a counting number.
Owner, 2026-12-22: "Haan, jodo" after the test render. Every call returns None on any failure, and the caller then
draws the plain ffmpeg card instead, so a film never stops on a graphic.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from core import media

VERSION = os.environ.get('HYPERFRAMES_VERSION', '0.10.59')
W, H = 1920, 1080

PAGE = r'''<!doctype html>
<html lang="hi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
<style>
  body { margin: 0; background: #14110f; }
  #root { position: relative; width: 1920px; height: 1080px; overflow: hidden; color: #f2eee6;
          font-family: 'Noto Sans Devanagari', 'Noto Sans', sans-serif;
          background: radial-gradient(ellipse at 50% 45%, #2a2016 0%, #14110f 72%); }
  .clip { position: absolute; inset: 0; }
  .center { display: grid; place-items: center; text-align: center; }
  .label { font-size: 38px; color: #c9a46a; }
  .title { font-size: 104px; font-weight: 800; margin: 14px 120px 8px; line-height: 1.25; }
  .rule { width: 0; height: 3px; background: #c9a46a; margin: 6px auto 0; }
  .sub { font-size: 38px; color: #a49c92; margin: 22px 220px 0; line-height: 1.4; }
  #line { position: absolute; left: 220px; right: 220px; top: 560px; height: 3px; background: #5a4a30; transform-origin: left; }
  .dot { position: absolute; top: 543px; width: 36px; height: 36px; margin-left: -18px; border-radius: 50%; background: #c9a46a; }
  .year { position: absolute; top: 455px; width: 420px; margin-left: -210px; text-align: center; font-size: 60px; font-weight: 800; }
  .what { position: absolute; top: 615px; width: 400px; margin-left: -200px; text-align: center; font-size: 34px; color: #d8d0c4; line-height: 1.35; }
  .heading { position: absolute; top: 300px; left: 0; right: 0; text-align: center; font-size: 40px; color: #c9a46a; }
  .count { font-size: 210px; font-weight: 900; color: #c9a46a; line-height: 1.1; }
</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="__SECONDS__" data-width="1920" data-height="1080">
  <section id="scene" class="clip" data-start="0" data-duration="__SECONDS__"></section>
</div>
<script>
const DATA = __DATA__;
const T = DATA.seconds;
const scene = document.getElementById('scene');
const el = (tag, cls, text, parent) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; (parent || scene).appendChild(e); return e; };
const tl = gsap.timeline({ paused: true });
if (DATA.kind === 'chapter') {
  scene.classList.add('center');
  const box = el('div', 'box');
  const label = el('div', 'label', DATA.label, box), title = el('div', 'title', DATA.title, box);
  const rule = el('div', 'rule', undefined, box), sub = el('div', 'sub', DATA.sub || '', box);
  tl.fromTo(label, {opacity: 0, y: -24}, {opacity: 1, y: 0, duration: .5, ease: 'power2.out'}, .15)
    .fromTo(title, {opacity: 0, scale: .9}, {opacity: 1, scale: 1, duration: .8, ease: 'power3.out'}, .35)
    .to(rule, {width: 480, duration: .7, ease: 'power2.inOut'}, .8)
    .fromTo(sub, {opacity: 0, y: 24}, {opacity: 1, y: 0, duration: .6}, 1.0);
} else if (DATA.kind === 'timeline') {
  if (DATA.heading) el('div', 'heading', DATA.heading);
  const line = el('div', ''); line.id = 'line';
  const n = DATA.points.length, step = n > 1 ? 1480 / (n - 1) : 0;
  tl.fromTo(line, {scaleX: 0}, {scaleX: 1, duration: 1.2, ease: 'power2.inOut'}, .3);
  DATA.points.forEach((p, i) => {
    const x = (n > 1 ? 220 + i * step : 960) + 'px';
    const dot = el('div', 'dot'), year = el('div', 'year', p.year), what = el('div', 'what', p.event);
    [dot, year, what].forEach(e => e.style.left = x);
    const at = .9 + i * Math.min(.6, (T - 2.4) / n);
    tl.fromTo(dot, {scale: 0}, {scale: 1, duration: .35, ease: 'back.out(2)'}, at)
      .fromTo(year, {opacity: 0, y: 18}, {opacity: 1, y: 0, duration: .45}, at + .1)
      .fromTo(what, {opacity: 0}, {opacity: 1, duration: .45}, at + .2);
  });
} else {
  scene.classList.add('center');
  const box = el('div', 'box');
  const count = el('div', 'count', '0', box), label = el('div', 'title', DATA.label, box);
  label.style.fontSize = '58px';
  const state = {n: 0};
  tl.fromTo(box, {opacity: 0, scale: .92}, {opacity: 1, scale: 1, duration: .5}, .1)
    .to(state, {n: DATA.value, duration: Math.min(1.8, T - 1.4), ease: 'power1.out',
      onUpdate() { count.textContent = Math.round(state.n).toLocaleString('en-IN') + (DATA.suffix || ''); }}, .3);
}
tl.fromTo(scene, {opacity: 1}, {opacity: 0, duration: .4}, T - .45);
window.__timelines = window.__timelines || {};
window.__timelines.main = tl;
</script>
</body>
</html>
'''


def available():
    return bool(shutil.which('npx')) and os.environ.get('MOTION_GRAPHICS', '1') != '0'


def render(work, index, data, seconds, log=print):
    """data: {kind: chapter, label, title, sub} | {kind: timeline, heading, points: [{year, event}]} |
    {kind: number, value, label, suffix}. Returns a 1920x1080 silent MP4 at the film's frame rate, encoded like
    the film's own shots so the shot list still joins without re-encoding; None on any failure."""
    if not available():
        return None
    folder = Path(work) / f'graphic{index:04d}'
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    payload = json.dumps({**data, 'seconds': round(seconds, 2)}, ensure_ascii=False).replace('</', '<\\/')
    (folder / 'index.html').write_text(PAGE.replace('__SECONDS__', f'{seconds:.2f}').replace('__DATA__', payload),
                                       encoding='utf-8')
    raw = folder / 'raw.mp4'
    try:
        done = subprocess.run(['npx', '-y', f'hyperframes@{VERSION}', 'render', '--output', str(raw.resolve()),
                               '--fps', str(media.FPS), '--quiet', str(folder.resolve())],
                              capture_output=True, text=True, timeout=300, env={**os.environ, 'CI': '1'})
        if done.returncode or not raw.exists():
            log(f'Graphic {index} ({data.get("kind")}) failed: {(done.stderr or done.stdout)[-400:]}')
            return None
        out = Path(work) / f'graphic{index:04d}.mp4'
        media.run('-i', raw.resolve(), '-an', '-vf', f'scale={W}:{H},fps={media.FPS},format=yuv420p',
                  '-t', f'{seconds:.3f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '22', '-pix_fmt', 'yuv420p',
                  out.resolve())
        return out
    except (OSError, subprocess.SubprocessError, RuntimeError) as error:
        log(f'Graphic {index} ({data.get("kind")}) failed: {error}')
        return None
    finally:
        shutil.rmtree(folder, ignore_errors=True)
