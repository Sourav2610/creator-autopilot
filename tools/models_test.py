"""Test: does each AI model named in MODELS write what we need? One small Hindi script per model, one call each.
Nothing is published and nothing goes to Telegram. With TOPIC set, a whole Short script (search, fact sheet, script,
fact check) is written instead, by the providers in AI_ONLY. Run by .github/workflows/models-test.yml.
"""
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import ai  # noqa: E402
from youtube import research, script  # noqa: E402

FACTS = {'people': [{'name': 'Vincenzo Peruggia', 'name_hi': 'विन्सेंज़ो पेरुगिया', 'role': 'thief', 'source': 'S1'}],
         'places': [{'name': 'Louvre', 'name_hi': 'लूव्र', 'source': 'S1'}],
         'dates': [{'when': '21 August 1911', 'what': 'the Mona Lisa was stolen', 'source': 'S1'}],
         'facts': [{'fact': 'The Mona Lisa was stolen from the Louvre in Paris on 21 August 1911.', 'source': 'S1'},
                   {'fact': 'The theft was noticed only the next day.', 'source': 'S1'},
                   {'fact': 'Vincenzo Peruggia had worked at the Louvre.', 'source': 'S1'},
                   {'fact': 'He kept the painting in his Paris apartment for about two years.', 'source': 'S1'},
                   {'fact': 'He was caught in Florence in December 1913 when he tried to sell it.', 'source': 'S1'},
                   {'fact': 'The painting returned to the Louvre in January 1914.', 'source': 'S1'}]}


def groq_models():
    key = os.environ.get('GROQ_API_KEY', '').strip()
    if key:
        request = Request(ai.MODEL_LISTS['groq'], headers={'User-Agent': 'creator-autopilot/1.0', 'Authorization': f'Bearer {key}'})
        with urlopen(request, timeout=30) as response:
            print('groq models now:', sorted(m['id'] for m in json.load(response)['data']))


def one(name):
    provider, model = name.split('/', 1)
    prompt = (f'Write a YouTube Short (45 to 55 seconds) in Hindi about the theft of the Mona Lisa.\n{script.STYLE}\n'
              'Return JSON: {"title": Hindi title under 90 characters, "beats": 7 or 8 beats}.\n'
              f'{script.BEAT_FORMAT}\nEach narration is ONE spoken sentence of 10 to 18 words; the whole Short is 85 to '
              f'125 words.\n\n{script.fact_block(FACTS)}')
    start = time.time()
    try:
        raw = ai._call(provider, model, script.SYSTEM, prompt, True, os.environ[ai.KEYS[provider]].strip())
        answer = script.repair(ai.parse_json(raw))
        problems = script.check_beats(answer.get('beats') or [], 'short')
    except Exception as error:
        print(f'\n### {name}: FAILED in {time.time() - start:.0f}s: {str(error)[:300]}')
        return
    print(f'\n### {name}: {"OK" if not problems else "REJECTED"} in {time.time() - start:.0f}s {problems[:4]}')
    print(answer.get('title'))
    for beat in answer.get('beats') or []:
        print('-', beat.get('narration'))


topic = os.environ.get('TOPIC', '').strip()
if topic:
    plan = script.search_plan(topic)
    found = research.collect(topic, plan, plan.get('keys'))
    print('sources:', len(found['sources']), 'material:', len(found['material']))
    facts = script.fact_sheet(topic, found['material'])
    print('facts:', len(facts['facts']), 'enough:', facts.get('enough'))
    whole = script.polish

    def shown(answer, *args):  # print the lines before the grammar pass too
        print('BEFORE:', *[b['narration'] for b in answer['beats']], sep='\n  ')
        return whole(answer, *args)
    script.polish = shown
    written = script.short(topic, found['material'], 1, 1, '', facts)
    print(written['title'])
    for beat in written['beats']:
        print('-', beat['narration'])
else:
    groq_models()
    for name in re.split(r'[\s,]+', os.environ.get('MODELS', '').strip()):
        if name:
            one(name)
