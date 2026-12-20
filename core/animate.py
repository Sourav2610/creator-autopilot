"""A real moving clip of the avatar scene (he breathes, turns, walks; hair, clothes and rain move).

Free image-to-video models on Hugging Face ZeroGPU Spaces, called with the owner's free HF token (HF_TOKEN).
A free account gets a few GPU minutes a day: about two or three clips, enough for the daily reel. When every
Space is busy or the quota is spent, the caller falls back to the depth-parallax background (core/motion.py).
The clip is played forward then backward and slowed a little so it covers the whole reel without a jump.
"""
import os
import shutil
import subprocess
from pathlib import Path

SPACES = [  # (space, api name, arguments)
    ('zerogpu-aoti/wan2-2-fp8da-aoti-faster', '/generate_video',
     lambda image, prompt: dict(input_image=image, prompt=prompt, steps=4, duration_seconds=5.0,
                                negative_prompt='static, frozen, blurry, distorted face, extra limbs, text, watermark',
                                guidance_scale=1, guidance_scale_2=1, seed=7, randomize_seed=False)),
    ('Lightricks/LTX-2-3', '/generate_video',
     lambda image, prompt: dict(input_image=image, prompt=prompt, duration=8.0, enhance_prompt=False, seed=7,
                                randomize_seed=False, height=768, width=512)),
]


def clip(picture, action, output, log=print):
    """Animate the picture; returns the path of a silent MP4, or None."""
    token = os.environ.get('HF_TOKEN', '').strip()
    if not token:
        log('no HF_TOKEN: moving clip skipped')
        return None
    from gradio_client import Client, handle_file
    prompt = (f'The man {action}. Natural, slow, cinematic movement; his hair and clothes move softly; the background '
              'is alive (rain, wind, light changes); gentle camera push in. Keep his face exactly the same, '
              'hand-painted anime film style.')
    for space, api, arguments in SPACES:
        try:
            try:
                client = Client(space, token=token, verbose=False)
            except TypeError:  # older gradio_client names it hf_token
                client = Client(space, hf_token=token, verbose=False)
            result = client.predict(**arguments(handle_file(str(picture)), prompt), api_name=api)
            video = result[0] if isinstance(result, (list, tuple)) else result
            video = video.get('video') if isinstance(video, dict) else video
            shutil.copyfile(video, output)
            log(f'Moving clip from {space}')
            return Path(output)
        except Exception as error:
            log(f'{space} could not animate: {str(error)[:160]}')
    return None


def cover(source, seconds, output, size=(1080, 1920), fps=30):
    """Stretch a short clip over the reel: forward, backward, forward ... slowed a touch, scaled to 9:16."""
    w, h = size
    length = float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                            '-of', 'default=nw=1:nk=1', str(source)]))
    slow = 1.25
    loops = max(0, int(seconds / (2 * length * slow)) + 1)
    graph = (f'[0:v]setpts={slow}*PTS,fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},'
             f'split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1,loop={loops}:32767:0[v]')
    subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(source),
                    '-filter_complex', graph, '-map', '[v]', '-an', '-t', f'{seconds:.2f}', '-c:v', 'libx264',
                    '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', str(output)], check=True)
    return Path(output)
