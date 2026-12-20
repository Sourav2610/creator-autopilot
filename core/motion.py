"""Bring a still picture to life without a GPU: 2.5D parallax from a depth map, plus weather.

A small depth model (Depth Anything V2 Small, Apache-2.0) tells near from far. Each frame the camera drifts and
pushes in; near things move more than the background, so the scene feels three-dimensional and alive. Rain, dust
or embers drift over it, chosen by mood. Output: a silent MP4 to use as the reel's moving background.
"""
import subprocess

import numpy as np

DEPTH_MODEL = 'depth-anything/Depth-Anything-V2-Small-hf'
WEATHER = {'sad': 'rain', 'romantic': 'dust', 'hopeful': 'dust', 'spiritual': 'embers'}


def depth_map(rgb):
    """0 = far, 1 = near, same size as the picture."""
    import cv2
    from PIL import Image
    from transformers import pipeline
    estimate = pipeline('depth-estimation', model=DEPTH_MODEL, device=-1)
    depth = np.asarray(estimate(Image.fromarray(rgb))['predicted_depth']).squeeze().astype(np.float32)
    depth = cv2.resize(depth, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_CUBIC)
    depth = (depth - depth.min()) / max(1e-6, depth.max() - depth.min())
    return cv2.GaussianBlur(depth, (0, 0), 6)  # soft edges: no tearing around the character


class Weather:
    def __init__(self, kind, w, h, rng):
        self.kind, self.w, self.h, self.rng = kind, w, h, rng
        count = {'rain': 420, 'dust': 140, 'embers': 90}[kind]
        self.x = rng.uniform(0, w, count)
        self.y = rng.uniform(0, h, count)
        self.z = rng.uniform(0.3, 1.0, count)  # nearer flakes are bigger and faster

    def step(self, frame, fps):
        import cv2
        overlay = np.zeros_like(frame)
        if self.kind == 'rain':
            self.y += 1500 / fps * self.z
            self.x += 120 / fps * self.z
            for x, y, z in zip(self.x, self.y, self.z):
                cv2.line(overlay, (int(x), int(y)), (int(x - 6 * z), int(y - 38 * z)), (200, 210, 225), 1, cv2.LINE_AA)
            alpha = 0.35
        else:
            rise = -1 if self.kind == 'embers' else 1
            self.y += rise * 40 / fps * self.z
            self.x += np.sin(self.y / 90 + self.z * 9) * 0.8
            colour = (60, 140, 255) if self.kind == 'embers' else (215, 225, 235)
            for x, y, z in zip(self.x, self.y, self.z):
                cv2.circle(overlay, (int(x), int(y)), max(1, int(3 * z)), colour, -1, cv2.LINE_AA)
            overlay = cv2.GaussianBlur(overlay, (0, 0), 1.6)
            alpha = 0.55
        self.y %= self.h
        self.x %= self.w
        return cv2.addWeighted(frame, 1.0, overlay, alpha, 0)


def living(picture, seconds, output, mood='sad', size=(1080, 1920), fps=30, seed=7, log=print):
    """Write a silent MP4 of the picture slowly coming alive (parallax camera move + weather)."""
    import cv2
    w, h = size
    bgr = cv2.imread(str(picture))
    scale = max(w * 1.18 / bgr.shape[1], h * 1.18 / bgr.shape[0])
    bgr = cv2.resize(bgr, (round(bgr.shape[1] * scale), round(bgr.shape[0] * scale)), interpolation=cv2.INTER_LANCZOS4)
    depth = depth_map(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    H, W = depth.shape
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    ox, oy = (W - w) / 2, (H - h) / 2
    rng = np.random.default_rng(seed)
    weather = Weather(WEATHER.get(mood, 'dust'), w, h, rng)
    frames = max(1, round(seconds * fps))
    sway = rng.choice([-1, 1])
    writer = subprocess.Popen(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo',
                               '-pix_fmt', 'bgr24', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-', '-c:v', 'libx264',
                               '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', str(output)],
                              stdin=subprocess.PIPE)
    near = depth[int(oy):int(oy) + h, int(ox):int(ox) + w]
    for n in range(frames):
        t = n / max(1, frames - 1)
        ease = 0.5 - 0.5 * np.cos(np.pi * t)
        push = 1 + 0.04 * ease  # the camera moves in; near things grow faster than far ones
        dx = sway * (W - w) * 0.25 * (ease - 0.5)
        dy = (H - h) * 0.06 * (0.5 - ease)
        breathe = 0.004 * np.sin(2 * np.pi * n / (fps * 4.5))
        zoom = push + breathe + 0.03 * ease * near  # per-pixel: closer = more zoom
        map_x = (xs - w / 2) / zoom + w / 2 + ox - dx * (0.35 + 0.65 * near)
        map_y = (ys - h / 2) / zoom + h / 2 + oy - dy * (0.35 + 0.65 * near)
        frame = cv2.remap(bgr, map_x.astype(np.float32), map_y.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        writer.stdin.write(weather.step(frame, fps).tobytes())
    writer.stdin.close()
    if writer.wait():
        raise RuntimeError('ffmpeg could not write the living background')
    log(f'Living background: {frames} frames, {weather.kind}')
    return output
