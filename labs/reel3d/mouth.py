"""mouth.py VOICE [START END] -> mouth.json: how far the mouth is open in each frame (24 a second), from the voice alone."""
import json
import subprocess
import sys

import numpy as np

RATE, FPS = 16000, 24
cut = ['-ss', sys.argv[2], '-to', sys.argv[3]] if len(sys.argv) > 3 else []
raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', sys.argv[1], *cut, '-ac', '1', '-ar', str(RATE), '-af',
                      'highpass=f=250,lowpass=f=2800', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
wave = np.frombuffer(raw, np.float32)
size = RATE // FPS
frames = int(np.ceil(len(wave) / size))
wave = np.pad(wave, (size, frames * size - len(wave) + size))
loud = np.array([np.sqrt(np.mean(wave[i * size:(i + 3) * size] ** 2)) for i in range(frames)])
loud = np.clip((loud - np.percentile(loud, 12)) / (np.percentile(loud, 96) - np.percentile(loud, 12)), 0, 1) ** 0.75
loud[loud < 0.10] = 0
smooth = np.convolve(np.pad(loud, 1, 'edge'), [0.22, 0.56, 0.22], 'valid')
json.dump([round(float(v), 3) for v in smooth], open('mouth.json', 'w'))
print(frames, 'frames')
