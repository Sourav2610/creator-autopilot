"""Runs inside the voice environment: how alike each recording is to the owner, by an independent speaker model.

argv: JSON {"notes": [wav], "clips": [wav], "out": json}. ECAPA (speechbrain, Apache 2.0) knows nothing about the cloning models.
"""
import json
import sys

import librosa
import torch
from speechbrain.inference.speaker import EncoderClassifier

job = json.load(open(sys.argv[1], encoding='utf-8'))
model = EncoderClassifier.from_hparams('speechbrain/spkrec-ecapa-voxceleb', savedir=job['out'] + '.model')


def voice(path):
    wave = torch.tensor(librosa.load(path, sr=16000)[0])[None]
    vector = model.encode_batch(wave).squeeze()
    return vector / vector.norm()


def pieces(path, seconds=6):
    """A long note as several short ones, so the comparison is with clips of the same length."""
    wave = librosa.load(path, sr=16000)[0]
    parts = [wave[i:i + seconds * 16000] for i in range(0, max(1, len(wave) - 3 * 16000), seconds * 16000)]
    vectors = [model.encode_batch(torch.tensor(p)[None]).squeeze() for p in parts]
    return [v / v.norm() for v in vectors]


notes = [pieces(path) for path in job['notes']]
everything = [v for note in notes for v in note]
centre = torch.stack(everything).mean(0)
centre = centre / centre.norm()
own = []
for n, note in enumerate(notes):  # his real voice against his other notes: the best any copy can hope for
    others = [v for m, other in enumerate(notes) if m != n for v in other]
    if others:
        mid = torch.stack(others).mean(0)
        own += [float(v @ (mid / mid.norm())) for v in note]
result = {'clips': [round(float(voice(path) @ centre), 3) for path in job['clips']],
          'real': [round(v, 3) for v in own]}
json.dump(result, open(job['out'], 'w'))
