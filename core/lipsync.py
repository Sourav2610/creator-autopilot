"""The owner's fixed stage avatar, lip-synced to any voice track with LatentSync (free Hugging Face ZeroGPU Space).

The Space takes at most 8 s of audio a call, so the voice is cut at its quietest moments into pieces under that,
each piece is lip-synced on the same still master frame, and the pieces are joined back at their exact lengths.
Silent pieces are not sent (no GPU time spent); a piece that fails keeps the still frame, so the reel still renders.
"""
import json
import os
import wave
from pathlib import Path

import numpy as np

from core import media

SPACE = 'fffiloni/LatentSync'
MASTER = Path(__file__).resolve().parent.parent / 'assets' / 'stage_master.jpg'
# A few seconds of the same stage, alive (breathing, gestures, shawl moving), made once from MASTER with Wan 2.2;
# played forward and back as long as the poem needs, so the body never freezes like a dummy.
BASE = MASTER.with_name('stage_base.mp4')
# The wardrobe: the same stage and the same man in different clothes, poses and shots (look_NN.jpg, made by the
# owner with Gemini), each with its calm moving clip look_NN.mp4. Reels rotate through the looks that have a clip.
LOOKS = MASTER.parent / 'looks'


def look(day, mood='sad', motion='still', log=print):
    """(picture, moving clip or None) for reel number `day`: a different outfit every day.

    'still': the look's own picture is the whole video (only the lips are re-drawn), so the face never drifts.
    'gentle': like still, but a look whose tested light-movement clip exists (look_XX_gentle.mp4: one slow hand
    gesture, breathing shoulders, same face, no smile) moves with it; looks without one stay still.
    For sad poems a look with a smile on the face is never chosen."""
    if motion not in ('still', 'gentle'):
        ready = sorted(p for p in LOOKS.glob('look_*.jpg') if p.with_suffix('.mp4').exists())
        if not ready:
            return MASTER, BASE
        chosen = ready[int(day) % len(ready)]
        return chosen, chosen.with_suffix('.mp4')
    pictures = sorted(LOOKS.glob('look_*.jpg')) or [MASTER]
    order = pictures[int(day) % len(pictures):] + pictures[:int(day) % len(pictures)]
    suitable = order
    if str(mood).lower() in ('sad', 'spiritual'):
        from core import quality
        known = LOOKS / 'expressions.json'  # measured once per look; new looks are measured here and kept
        saved = json.loads(known.read_text(encoding='utf-8')) if known.exists() else {}
        suitable = []
        for picture in order:
            if picture.name in saved:
                smile = saved[picture.name]['smile']
            else:
                try:
                    smile, sorrow = quality.expression(picture)
                    saved[picture.name] = {'smile': round(smile, 3), 'sorrow': round(sorrow, 3)}
                    known.write_text(json.dumps(saved, indent=1), encoding='utf-8')
                except Exception as error:
                    log(f'look expression unreadable ({picture.name}): {str(error)[:80]}')
                    continue
            if smile < 0.15:
                suitable.append(picture)
            else:
                log(f'{picture.name} skipped: smiling ({smile:.2f}) for a {mood} poem')
    if motion == 'gentle':
        for picture in suitable:
            moving = picture.with_name(picture.stem + '_gentle.mp4')
            if moving.exists():
                return picture, moving
        log('no tested light-movement clip yet for a suitable look: still picture')
    return (suitable or order)[0], None


SIZE = (720, 1280)
LIMIT = 7.6  # seconds per piece; the Space trims audio at 8 s


def _pieces(voice, rate, limit=LIMIT):
    """[(start, end)] sample ranges under `limit` seconds, cut at the quietest 50 ms near each boundary."""
    frame = rate // 20
    energy = np.array([np.sqrt(np.mean(voice[i:i + frame] ** 2)) for i in range(0, len(voice) - frame + 1, frame)])
    cuts, start = [], 0
    while len(voice) - start > limit * rate:
        low, high = (start + int(rate * limit * 0.55)) // frame, (start + int(rate * limit)) // frame
        quiet = low + int(np.argmin(energy[low:high]))
        cuts.append((start, quiet * frame))
        start = quiet * frame
    cuts.append((start, len(voice)))
    return cuts


def _client(token):
    from gradio_client import Client
    try:
        return Client(SPACE, token=token or None, verbose=False)
    except TypeError:  # older gradio_client names it hf_token
        return Client(SPACE, hf_token=token or None, verbose=False)


def _sync(clients, video, audio, out, log):
    for name, make in clients:
        try:
            result = make().predict(*(__import__('gradio_client').handle_file(str(p)) for p in (video, audio)),
                                    api_name='/generate_lip_sync_video')
            path = result.get('video') if isinstance(result, dict) else result
            if isinstance(path, (list, tuple)):
                path = path[0]
            if isinstance(path, dict):
                path = path.get('video') or path.get('path')
            Path(out).write_bytes(Path(path).read_bytes())
            return True
        except Exception as error:
            log(f'lip-sync ({name}) failed: {str(error)[:160]}')
    return False


def stage_video(voice, output, folder, log=print, master=MASTER, base=BASE):
    """Path of a SIZE video exactly as long as `voice` (array at media.RATE) with the avatar speaking it.

    Returns (path, synced_pieces, speaking_pieces)."""
    folder = Path(folder) / 'lipsync'
    folder.mkdir(parents=True, exist_ok=True)
    rate = media.RATE
    still = folder / 'still.mp4'
    total = len(voice) / rate
    if base and Path(base).exists():
        media.run('-i', Path(base).resolve(), '-filter_complex',
                  f'[0]fps=25,scale={SIZE[0]}:{SIZE[1]}:force_original_aspect_ratio=increase:flags=lanczos,'
                  f'crop={SIZE[0]}:{SIZE[1]},split[f][r];[r]reverse[b];[f][b]concat=n=2:v=1,'
                  f'loop=-1:size=2000,trim=duration={total + 1:.2f},setpts=PTS-STARTPTS',
                  '-an', '-c:v', 'libx264', '-crf', 16, '-pix_fmt', 'yuv420p', still)
    else:  # Master frame without the bottom strip (the image model's corner mark), filled to 9:16.
        media.run('-loop', 1, '-i', Path(master).resolve(), '-vf',
                  f'crop=iw:ih*0.95:0:0,scale={SIZE[0]}:{SIZE[1]}:force_original_aspect_ratio=increase,'
                  f'crop={SIZE[0]}:{SIZE[1]},format=yuv420p', '-t', total + 1, '-r', 25, '-c:v', 'libx264', '-crf', 16,
                  still)
    from core import kaggle_lipsync
    if kaggle_lipsync.ready():  # first choice: the whole poem in one go on Kaggle's free GPU
        whole = folder / 'voice_all.wav'
        with wave.open(str(whole), 'wb') as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(rate)
            handle.writeframes((np.clip(voice, -1, 1) * 32767).astype(np.int16).tobytes())
        made = kaggle_lipsync.sync(still, whole, folder / 'kaggle_out.mp4', folder, log=log)
        if made:
            media.run('-i', made, '-an', '-vf', f'scale={SIZE[0]}:{SIZE[1]},fps=25,tpad=stop_mode=clone:stop_duration=2',
                      '-t', f'{total:.3f}', '-c:v', 'libx264', '-crf', 16, '-pix_fmt', 'yuv420p', Path(output).resolve())
            return Path(output), 1, 1
    token = os.environ.get('HF_TOKEN', '').strip()
    clients = [('account', lambda: _client(token))] if token else []
    clients.append(('guest', lambda: _client('')))
    parts, synced, speaking = [], 0, 0
    for n, (a, b) in enumerate(_pieces(voice, rate)):
        seconds = (b - a) / rate
        piece = folder / f'piece_{n:02d}.mp4'
        made = folder / f'synced_{n:02d}.mp4'
        chunk = voice[a:b]
        talking = float(np.max(np.abs(chunk))) > 0.05 if len(chunk) else False
        ok = False
        segment = folder / f'base_{n:02d}.mp4'
        media.run('-ss', f'{a / rate:.3f}', '-i', still, '-t', f'{seconds:.3f}', '-c:v', 'libx264', '-crf', 16,
                  '-pix_fmt', 'yuv420p', segment)
        if talking:
            speaking += 1
            wav = folder / f'voice_{n:02d}.wav'
            with wave.open(str(wav), 'wb') as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(rate)
                handle.writeframes((np.clip(chunk, -1, 1) * 32767).astype(np.int16).tobytes())
            ok = _sync(clients, segment, wav, made, log)
            synced += ok
            log(f'lip-sync piece {n + 1}: {seconds:.1f}s {"done" if ok else "kept still"}')
        source = made if ok else segment
        # Exact length: hold the last frame if the model returned a little less, cut if more.
        media.run('-i', source, '-an', '-vf', f'scale={SIZE[0]}:{SIZE[1]},fps=25,tpad=stop_mode=clone:stop_duration=1',
                  '-t', f'{seconds:.3f}', '-c:v', 'libx264', '-crf', 16, '-pix_fmt', 'yuv420p', piece)
        parts.append(piece)
    listing = folder / 'list.txt'
    listing.write_text(''.join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding='utf-8')
    media.run('-f', 'concat', '-safe', 0, '-i', listing, '-c', 'copy', Path(output).resolve())
    return Path(output), synced, speaking
