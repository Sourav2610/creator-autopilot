"""The channel's own face: Sourav's reference photos (sent to the bot) become the host shots.

host_photos() downloads the saved photos, keeps those with one clear, large, frontal face and ranks them.
The best one opens every film as an intro ("Main hoon Sourav Mahadev...") with the same 2.5D camera as the
story shots, so the brand face is always the real owner and never an AI guess.
"""
from pathlib import Path

import numpy as np

from core import telegram, worker_api


YUNET = 'https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx'


def _model():
    from urllib.request import urlopen
    path = Path.home() / '.cache' / 'yunet.onnx'
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(YUNET, timeout=60) as response:
            path.write_bytes(response.read())
    return str(path)


def _faces(rgb):
    """Face boxes (x, y, w, h) with OpenCV's YuNet detector (the old Haar cascades are gone in OpenCV 5)."""
    import cv2
    h, w = rgb.shape[:2]
    scale = min(1.0, 960 / max(h, w))
    small = cv2.resize(rgb, (int(w * scale), int(h * scale))) if scale < 1 else rgb
    detector = cv2.FaceDetectorYN.create(_model(), '', (small.shape[1], small.shape[0]), 0.8)
    _, found = detector.detect(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))
    boxes = [] if found is None else [tuple(int(v / scale) for v in f[:4]) for f in found]
    return [b for b in boxes if b[2] >= max(60, w // 10)]


def host_photos(folder, limit=12, log=print):
    """[(path, (x, y, w, h)), ...] best first: one face, large, sharp. Empty when no photos were sent."""
    import cv2
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        ids = worker_api.memory_get('face_refs') or []
    except Exception as error:
        log(f'face references unavailable: {error}')
        return []
    ranked = []
    for n, file_id in enumerate(ids[-40:]):
        try:
            path = telegram.download(file_id, folder / f'ref{n:02d}.jpg')
            rgb = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
        except Exception as error:
            log(f'reference {n} unreadable: {str(error)[:80]}')
            continue
        faces = _faces(rgb)
        if len(faces) != 1:
            continue
        x, y, w, h = faces[0]
        size = w * h / (rgb.shape[0] * rgb.shape[1])
        sharp = cv2.Laplacian(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)[y:y + h, x:x + w], cv2.CV_64F).var()
        ranked.append((size * 2 + min(sharp, 400) / 400, path, (x, y, w, h)))
    ranked.sort(key=lambda item: -item[0])
    log(f'Host photos usable: {len(ranked)} of {len(ids)}')
    return [(path, box) for _, path, box in ranked[:limit]]


def portrait(path, box, vertical=True):
    """Crop a host photo around the face for the frame shape (face in the upper third)."""
    import cv2
    rgb = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
    H, W = rgb.shape[:2]
    x, y, w, h = box
    aspect = 9 / 16 if vertical else 16 / 9
    ch = min(H, int(h * (4.2 if vertical else 3.2)))
    cw = int(ch * aspect)
    if cw > W:
        cw, ch = W, int(W / aspect)
    cx, cy = x + w / 2, y + h / 2
    x0 = int(np.clip(cx - cw / 2, 0, W - cw))
    y0 = int(np.clip(cy - ch * (0.36 if vertical else 0.42), 0, H - ch))
    return rgb[y0:y0 + ch, x0:x0 + cw]
