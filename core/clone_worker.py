"""Runs inside the separate voice environment (see core/owner_voice.py), so its pinned packages never clash
with the main ones. Reads {"ref": wav, "lines": [...], "out": folder, "pace": float}; writes line_NN.wav files.

Chatterbox Multilingual (Resemble AI, MIT licence) clones a voice from ~10 seconds of reference audio and
speaks Hindi. Every clip carries Resemble's inaudible PerTh watermark.
"""
import json
import sys

import torch
import torchaudio
from chatterbox.mtl_tts import ChatterboxMultilingualTTS


_load = torch.load


def _cpu_load(*args, **kwargs):  # the published checkpoints were saved on GPU; this runner has none
    kwargs.setdefault('map_location', torch.device('cpu'))
    return _load(*args, **kwargs)


torch.load = _cpu_load


def main():
    job = json.loads(open(sys.argv[1], encoding='utf-8').read())
    torch.set_num_threads(4)
    if job.get('mode') == 'convert':
        # Voice conversion: a clear Hindi narrator says the words, then only the voice is swapped for the
        # owner's, so pronunciation stays exact and the timbre is his.
        from chatterbox.vc import ChatterboxVC
        model = ChatterboxVC.from_pretrained(device='cpu')
        model.set_target_voice(job['ref'])
        for n, source in enumerate(job['sources']):
            wav = model.generate(source)
            torchaudio.save(f"{job['out']}/line_{n:02d}.wav", wav, model.sr)
            print(f'voice line {n + 1}/{len(job["sources"])} (converted)', flush=True)
        return
    model = ChatterboxMultilingualTTS.from_pretrained(device='cpu')  # must be the string: the loader compares it to "cpu"
    model.prepare_conditionals(job['ref'], exaggeration=job.get('emotion', 0.5))
    for n, line in enumerate(job['lines']):
        wav = model.generate(line, language_id='hi', exaggeration=job.get('emotion', 0.5),
                             cfg_weight=job.get('pace', 0.4), temperature=0.7)
        torchaudio.save(f"{job['out']}/line_{n:02d}.wav", wav, model.sr)
        print(f'voice line {n + 1}/{len(job["lines"])}', flush=True)


if __name__ == '__main__':
    main()
