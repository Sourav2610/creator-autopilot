"""Test: what the owner's newly added keys open, without spending anything. Read-only calls only:
ElevenLabs subscription (plan, characters left, voice cloning allowed) and OpenAI model list. Nothing is generated.
Run by .github/workflows/keys-test.yml.
"""
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def get(url, headers):
    try:
        with urlopen(Request(url, headers=headers), timeout=60) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, error.read(600).decode('utf-8', 'replace')
    except OSError as error:
        return 0, str(error)


eleven = os.environ.get('ELEVENLABS', '').strip()
if eleven:
    status, sub = get('https://api.elevenlabs.io/v1/user/subscription', {'xi-api-key': eleven})
    if status == 200:
        keep = ('tier', 'status', 'character_count', 'character_limit', 'next_character_count_reset_unix',
                'can_use_instant_voice_cloning', 'can_use_professional_voice_cloning', 'voice_limit',
                'voice_slots_used', 'professional_voice_limit')
        print('elevenlabs:', status, {k: sub.get(k) for k in keep})
    else:
        print('elevenlabs:', status, str(sub)[:400])
else:
    print('elevenlabs: no key')

for name in ('OPEN_AI', 'OPEN_AI2', 'OPEN_AI_PERSONAL'):
    openai = os.environ.get(name, '').strip()
    if not openai:
        print(f'{name}: no key')
        continue
    status, models = get('https://api.openai.com/v1/models', {'Authorization': f'Bearer {openai}'})
    names = sorted(m['id'] for m in models.get('data', [])) if isinstance(models, dict) else []
    print(f'{name} models:', status, len(names),
          [n for n in names if any(w in n for w in ('image', 'sora', 'gpt-5.5', 'tts'))][:20] if names else str(models)[:400])
videogen = os.environ.get('VIDEOGEN', '').strip()
if videogen:
    # Read-only: who the key belongs to. Only the status and field names are printed (the reply has the email,
    # and run logs are public).
    status, me = get('https://api.videogen.io/v1/me', {'Authorization': f'Bearer {videogen}'})
    print('videogen /v1/me:', status, sorted(me) if isinstance(me, dict) else str(me)[:300])
else:
    print('videogen: no key')
