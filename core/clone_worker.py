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


def hindi_weights(model):
    """Resemble's Hindi-only weights (Chatterbox Multilingual V3, MIT licence) in the same model."""
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file
    repo = 'ResembleAI/Chatterbox-Multilingual-hi'
    model.t3.load_state_dict(load_file(hf_hub_download(repo, 't3_hi.safetensors')))
    result = model.s3gen.load_state_dict(load_file(hf_hub_download(repo, 's3gen_v3.safetensors')), strict=False)
    print(f'Hindi weights loaded; decoder: {len(result.missing_keys)} missing, {len(result.unexpected_keys)} unexpected', flush=True)


def likeness(model, first, others):
    """How alike the voices are to `first`, 0..1, by the model's own speaker encoder."""
    import librosa
    import numpy as np
    waves = [librosa.load(path, sr=16000)[0] for path in [first, *others]]
    vectors = [model.ve.embeds_from_wavs([wave], sample_rate=16000).mean(axis=0) for wave in waves]
    return [round(float(np.dot(vectors[0], v) / (np.linalg.norm(vectors[0]) * np.linalg.norm(v))), 3) for v in vectors[1:]]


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
    if job.get('weights') == 'hi':
        hindi_weights(model)
    model.prepare_conditionals(job['ref'], exaggeration=job.get('emotion', 0.5))
    for n, line in enumerate(job['lines']):
        wav = model.generate(line, language_id='hi', exaggeration=job.get('emotion', 0.5),
                             cfg_weight=job.get('pace', 0.4), temperature=0.7)
        torchaudio.save(f"{job['out']}/line_{n:02d}.wav", wav, model.sr)
        print(f'voice line {n + 1}/{len(job["lines"])}', flush=True)
    if job.get('compare'):
        made = [f"{job['out']}/line_{n:02d}.wav" for n in range(len(job['lines']))]
        with open(f"{job['out']}/likeness.json", 'w') as handle:
            json.dump({'new lines': likeness(model, job['ref'], made), 'his own other notes': likeness(model, job['ref'], job['compare'])}, handle)


if __name__ == '__main__':
    main()
