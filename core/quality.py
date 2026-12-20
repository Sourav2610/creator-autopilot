"""Automatic quality check for the stage reel: nothing reaches the owner for approval unless it passes.

Measured on the finished video, with free CPU models:
- identity: every sampled frame's face against the look's own picture (OpenCV SFace; the same picture scores
  about 0.9, a drifted or different face falls well below the limit),
- lip-sync: how closely the mouth opening follows the loudness of the voice (MediaPipe face landmarks,
  best match within a few frames), and whether the mouth rests while the voice pauses,
- extra motion: how far the head wanders from its slow path (camera push removed).
"""
import json
import os
import subprocess
from pathlib import Path
from urllib.request import urlretrieve

import numpy as np

MODELS = Path(os.environ.get('QUALITY_MODELS', Path.home() / '.cache' / 'quality'))
FILES = {
    'face_landmarker.task': 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
    'yunet.onnx': 'https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx',
    'sface.onnx': 'https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx',
}
LIMITS = {'identity_min': 0.72, 'lips_min': 0.35, 'rest_max': 0.6, 'wander_max': 0.05, 'smile_max_sad': 0.25}


def _model(name):
    path = MODELS / name
    if not path.exists():
        MODELS.mkdir(parents=True, exist_ok=True)
        urlretrieve(FILES[name], path)
    return str(path)


def _frames(video, fps=25):
    import cv2
    capture = cv2.VideoCapture(str(video))
    native = capture.get(cv2.CAP_PROP_FPS) or fps
    step, index, out = native / fps, 0, []
    wanted = 0.0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if index >= wanted - 1e-6:
            out.append(frame)
            wanted += step
        index += 1
    capture.release()
    return out


def _loudness(audio, count, fps=25):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(audio), '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    samples = np.frombuffer(raw, np.float32)
    hop = 16000 // fps
    rms = np.array([np.sqrt(np.mean(samples[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(count)])
    return rms


class _Faces:
    def __init__(self):
        import cv2
        self.cv2 = cv2
        self.detector = cv2.FaceDetectorYN.create(_model('yunet.onnx'), '', (320, 320), 0.6)
        self.recognizer = cv2.FaceRecognizerSF.create(_model('sface.onnx'), '')

    def feature(self, image):
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(image)
        if faces is None or not len(faces):
            return None
        face = max(faces, key=lambda f: f[2] * f[3])
        return self.recognizer.feature(self.recognizer.alignCrop(image, face))

    def box(self, image):
        height, width = image.shape[:2]
        self.detector.setInputSize((width, height))
        _, faces = self.detector.detect(image)
        if faces is None or not len(faces):
            return None
        return max(faces, key=lambda f: f[2] * f[3])[:4]

    def same(self, a, b):
        return float(self.recognizer.match(a, b, self.cv2.FaceRecognizerSF_FR_COSINE))


def _mediapipe():
    try:
        import mediapipe  # noqa: F401
    except ImportError:
        import sys
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'mediapipe'], check=True)


def expression(picture):
    """(smile, sorrow) of a still picture, 0..1: picks a look that suits the poem's mood."""
    import cv2
    _mediapipe()
    frame = cv2.imread(str(picture))
    _, _, _, mood = _landmarks([frame], _Faces())
    return tuple(float(x) for x in mood[0])


def _landmarks(frames, faces, fps=25):
    import cv2
    _mediapipe()
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    options = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=_model('face_landmarker.task')),
                                           running_mode=vision.RunningMode.VIDEO, num_faces=1,
                                           output_face_blendshapes=True)
    opening, centre, width, mood = [], [], [], []
    with vision.FaceLandmarker.create_from_options(options) as marker:
        box = None
        for index, frame in enumerate(frames):
            if index % 25 == 0 or box is None:  # the face's square, refreshed each second, enlarged for small faces
                found_box = faces.box(frame)
                if found_box is not None:
                    x, y, w, h = found_box
                    side = int(max(w, h) * 2.2)
                    x0 = int(min(max(x + w / 2 - side / 2, 0), max(frame.shape[1] - side, 0)))
                    y0 = int(min(max(y + h / 2 - side / 2, 0), max(frame.shape[0] - side, 0)))
                    box = (x0, y0, min(side, frame.shape[1] - x0), min(side, frame.shape[0] - y0))
            x0, y0, cw, ch = box or (0, 0, frame.shape[1], frame.shape[0])
            crop = cv2.resize(frame[y0:y0 + ch, x0:x0 + cw], (512, int(512 * ch / cw)))
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
            found = marker.detect_for_video(image, int(index * 1000 / fps))
            if not found.face_landmarks:
                opening.append(np.nan), centre.append((np.nan, np.nan)), width.append(np.nan)
                mood.append((np.nan, np.nan))
                continue
            shapes = {b.category_name: b.score for b in found.face_blendshapes[0]}
            mood.append(((shapes.get('mouthSmileLeft', 0) + shapes.get('mouthSmileRight', 0)) / 2,
                         (shapes.get('browInnerUp', 0) + shapes.get('mouthFrownLeft', 0)
                          + shapes.get('mouthFrownRight', 0)) / 3))
            points = np.array([(x0 + p.x * cw, y0 + p.y * ch) for p in found.face_landmarks[0]])
            face_height = np.linalg.norm(points[10] - points[152])
            opening.append(np.linalg.norm(points[13] - points[14]) / face_height)
            centre.append(points[[1, 10, 152, 234, 454]].mean(axis=0))
            width.append(np.linalg.norm(points[234] - points[454]))
    return np.array(opening), np.array(centre, dtype=float), np.array(width), np.array(mood, dtype=float)


def _lips(opening, loud):
    """Best correlation of mouth opening with voice loudness within +-4 frames; and mouth rest in pauses."""
    good = ~np.isnan(opening)
    if good.sum() < 25:
        return 0.0, 1.0
    level = np.log(loud + 1e-4)
    best = -1.0
    for lag in range(-4, 5):
        a = opening[max(0, lag):len(opening) + min(0, lag)]
        b = level[max(0, -lag):len(level) - max(0, lag)]
        n = min(len(a), len(b))
        a, b = a[:n], b[:n]
        keep = ~np.isnan(a)
        if keep.sum() > 25 and np.std(a[keep]) > 1e-6:
            best = max(best, float(np.corrcoef(a[keep], b[keep])[0, 1]))
    quiet = loud < 0.08 * np.percentile(loud, 95)
    # a pause counts when it lasts at least 8 frames (a third of a second)
    run = np.convolve(quiet.astype(int), np.ones(8, int), 'same') >= 8
    speaking = ~quiet & good
    pause = run & good
    if pause.sum() < 5 or speaking.sum() < 5:
        return best, 0.0
    rest = float(np.nanmean(opening[pause]) / (np.nanmean(opening[speaking]) + 1e-6))
    return best, rest


def _wander(centre, width):
    """How far the head strays from its slow path, as a share of face width (the camera push is removed)."""
    keep = ~np.isnan(centre[:, 0])
    if keep.sum() < 25:
        return 1.0
    t = np.arange(len(centre))[keep]
    points = centre[keep]
    straying = []
    for axis in (0, 1):
        trend = np.polyval(np.polyfit(t, points[:, axis], 2), t)
        straying.append(points[:, axis] - trend)
    distance = np.hypot(*straying)
    return float(np.percentile(distance, 95) / np.nanmedian(width))


SAD = {'sad', 'dard', 'judaai', 'bewafai', 'tanhai', 'spiritual', 'intezaar'}


def check(video, reference, voice=None, log=print, limits=None, mood='sad'):
    """Scores and problems of one reel; passed is True only when every measure is within its limit."""
    import cv2
    limits = {**LIMITS, **(limits or {})}
    frames = _frames(video)
    faces = _Faces()
    wanted = faces.feature(cv2.imread(str(reference)))
    identity = []
    for frame in frames[::12]:
        found = faces.feature(frame)
        identity.append(faces.same(wanted, found) if found is not None and wanted is not None else 0.0)
    identity = np.array(identity) if identity else np.zeros(1)
    opening, centre, width, faces_mood = _landmarks(frames, faces)
    loud = _loudness(voice or video, len(frames))
    lips, rest = _lips(opening, loud)
    wander = _wander(centre, width)
    scores = {'identity_min': round(float(np.percentile(identity, 5)), 3),
              'identity_mean': round(float(identity.mean()), 3),
              'lips': round(lips, 3), 'rest': round(rest, 3), 'wander': round(wander, 3),
              'face_found': round(float((~np.isnan(opening)).mean()), 3),
              'smile': round(float(np.nanpercentile(faces_mood[:, 0], 90)), 3) if len(faces_mood) else 0.0,
              'sorrow': round(float(np.nanmean(faces_mood[:, 1])), 3) if len(faces_mood) else 0.0}
    problems = []
    if scores['identity_min'] < limits['identity_min']:
        problems.append(f'chehra badal raha hai (milan {scores["identity_min"]} < {limits["identity_min"]})')
    if scores['lips'] < limits['lips_min']:
        problems.append(f'hoth awaaz se nahi mil rahe (lip-sync {scores["lips"]} < {limits["lips_min"]})')
    if scores['rest'] > limits['rest_max']:
        problems.append(f'chup rehne par bhi muh hil raha hai ({scores["rest"]} > {limits["rest_max"]})')
    if scores['wander'] > limits['wander_max']:
        problems.append(f'sir faltu hil raha hai ({scores["wander"]} > {limits["wander_max"]})')
    if str(mood).lower() in SAD and scores['smile'] > limits['smile_max_sad']:
        problems.append(f'dard bhari shayari par chehre par muskaan ({scores["smile"]} > {limits["smile_max_sad"]})')
    if scores['face_found'] < 0.9:
        problems.append(f'chehra har frame mein nahi dikh raha ({scores["face_found"]})')
    log(f'Quality: {json.dumps(scores)} -> {"PASS" if not problems else "; ".join(problems)}')
    return {'scores': scores, 'problems': problems, 'passed': not problems}


def clip_check(video, picture, log=print):
    """How much of a moving look clip (from its start) keeps the look's own face, head place and mood.

    Returns {'seconds', 'identity_min', 'smile', 'motion'}: seconds is the stable start (face still the same
    person, median of 3 samples >= 0.75, head moved under 8% of a face width, face always found); motion is how much the body and
    hands move below the face there (mean pixel change per frame, 0 = frozen)."""
    import cv2
    capture = cv2.VideoCapture(str(video))
    fps = capture.get(cv2.CAP_PROP_FPS) or 16
    frames = []
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        frames.append(frame)
    faces = _Faces()
    wanted = faces.feature(cv2.imread(str(picture)))
    first = faces.box(frames[0]) if frames else None
    empty = {'seconds': 0.0, 'identity_min': 0.0, 'smile': 1.0, 'motion': 0.0}
    if wanted is None or first is None:
        return empty
    stable, identity = 0, []
    for index in range(0, len(frames), 2):
        box = faces.box(frames[index])
        found = faces.feature(frames[index])
        same = faces.same(wanted, found) if found is not None else 0.0
        moved = 1.0 if box is None else np.hypot(box[0] + box[2] / 2 - first[0] - first[2] / 2,
                                                 box[1] + box[3] / 2 - first[1] - first[3] / 2) / first[2]
        recent = identity[-2:] + [same]  # a 3-sample median: one noisy frame does not end the clip
        if float(np.median(recent)) < 0.75 or moved > 0.08:
            break
        identity.append(same)
        stable = index + 1
    kept = frames[:stable]
    if len(kept) < 3:
        return {**empty, 'identity_min': round(min(identity or [0.0]), 3)}
    _, _, _, mood = _landmarks(kept, faces, fps=fps)
    x, y, w, h = (int(v) for v in first)
    top = min(y + int(h * 1.6), kept[0].shape[0] - 1)
    below = [cv2.cvtColor(f[top:], cv2.COLOR_BGR2GRAY).astype(np.float32) for f in kept]
    motion = float(np.mean([np.abs(a - b).mean() for a, b in zip(below, below[1:])]))
    result = {'seconds': round(stable / fps, 2), 'identity_min': round(float(np.percentile(identity, 5)), 3),
              'smile': round(float(np.nanpercentile(mood[:, 0], 90)), 3) if len(mood) else 1.0,
              'motion': round(motion, 2)}
    log(f'Clip check {Path(video).name}: {json.dumps(result)}')
    return result


if __name__ == '__main__':
    import sys
    print(check(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None))
