"""Text AI with automatic fallback across providers.

Every provider whose key is present in the environment is tried in the order of
config/settings.json -> ai.text_chain. A provider that fails, hits its limit or returns
an answer that does not pass `check` is skipped and the next one is used, so one
provider's quota or outage never stops a job. Standard library only.
"""
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SETTINGS = json.loads((Path(__file__).resolve().parent.parent / 'config' / 'settings.json').read_text(encoding='utf-8'))
KEYS = {
    'gemini': 'GEMINI_API_KEY',
    'groq': 'GROQ_API_KEY',
    'openrouter': 'OPENROUTER_API_KEY',
    'cloudflare': 'CLOUDFLARE_AI_TOKEN',
    'anthropic': 'ANTHROPIC_API_KEY',
    'openai': 'OPENAI_API_KEY',
    'cerebras': 'CEREBRAS_API_KEY',
    'mistral': 'MISTRAL_API_KEY',
    'ollama': 'OLLAMA_LOCAL',  # an open model run on the runner itself: no key, no quota, the last resort
}
OPENAI_STYLE = {
    'groq': 'https://api.groq.com/openai/v1/chat/completions',
    'openrouter': 'https://openrouter.ai/api/v1/chat/completions',
    'openai': 'https://api.openai.com/v1/chat/completions',
    'cerebras': 'https://api.cerebras.ai/v1/chat/completions',
    'mistral': 'https://api.mistral.ai/v1/chat/completions',
}


class ProviderError(Exception):
    pass


CALL_DEADLINE = 120  # seconds for a whole answer; a slow trickling reply is abandoned


class Deadline(Exception):
    pass


def _within(seconds, call, *args):
    """Run call(*args) for at most `seconds`. An abandoned call sits in a daemon thread, so it never keeps the job alive."""
    box = {}

    def run():
        try:
            box['value'] = call(*args)
        except BaseException as error:
            box['error'] = error
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise Deadline()
    if 'error' in box:
        raise box['error']
    return box['value']


def _fetch(request, timeout):
    with urlopen(request, timeout=timeout) as response:
        raw = response.read()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise ProviderError(f'not JSON ({len(raw)} bytes): {raw[:200]!r}') from None


def _post(url, body, headers, timeout=60):
    request = Request(url, data=json.dumps(body).encode(), method='POST',
                      headers={'Content-Type': 'application/json', 'User-Agent': 'creator-autopilot/1.0', **headers})
    try:
        return _within(CALL_DEADLINE, _fetch, request, timeout)
    except Deadline:
        raise ProviderError(f'no complete answer within {CALL_DEADLINE}s') from None
    except HTTPError as error:
        detail = error.read(600).decode('utf-8', 'replace')
        detail = re.sub(r' in organization `[^`]*`| service tier `[^`]*`', '', detail)  # run logs are public
        raise ProviderError(f'HTTP {error.code}: {detail}') from None
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        raise ProviderError(str(error)) from None


OLLAMA = 'http://127.0.0.1:11434'
OLLAMA_DEADLINE = 1800  # a CPU-only runner writes slowly; it is the fallback, so it may take its time


def _ollama_up(model):
    """Install Ollama on the runner, start it and pull the model the first time it is needed."""
    import shutil
    import subprocess

    def alive():
        try:
            with urlopen(f'{OLLAMA}/api/tags', timeout=3) as response:
                return [m['name'] for m in json.load(response).get('models', [])]
        except (URLError, OSError, ValueError):
            return None
    if alive() is None:
        if not shutil.which('ollama'):
            subprocess.run('curl -fsSL https://ollama.com/install.sh | sh', shell=True, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=600)
        subprocess.Popen(['ollama', 'serve'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={**os.environ, 'OLLAMA_KEEP_ALIVE': '2h'})
        for _ in range(60):
            if alive() is not None:
                break
            time.sleep(1)
    names = alive() or []
    if not any(n == model or n == f'{model}:latest' for n in names):
        subprocess.run(['ollama', 'pull', model], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.STDOUT, timeout=1200)


def _call_ollama(model, system, prompt, json_mode, ctx=16384):
    try:
        _ollama_up(model)
    except Exception as error:
        raise ProviderError(f'Ollama setup failed: {error}') from None
    body = {'model': model, 'stream': False, 'options': {'temperature': 0.7, 'num_ctx': ctx},
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
            **({'format': 'json'} if json_mode else {})}
    request = Request(f'{OLLAMA}/api/chat', data=json.dumps(body).encode(), method='POST',
                      headers={'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=OLLAMA_DEADLINE) as response:
            reply = json.load(response)
    except (HTTPError, URLError, TimeoutError, ValueError) as error:
        raise ProviderError(f'Ollama: {error}') from None
    text = (reply.get('message') or {}).get('content') or ''
    if not text.strip():
        raise ProviderError('Ollama gave an empty answer')
    return text


def local_json(model, system, prompt, ctx=8192):
    """One JSON answer from a model run on this machine with Ollama (raises ProviderError)."""
    raw = _call_ollama(model, system, prompt, True, ctx)
    try:
        answer = parse_json(raw)
    except (json.JSONDecodeError, ValueError) as error:
        raise ProviderError(f'Ollama gave no JSON: {error}') from None
    if not isinstance(answer, dict):
        raise ProviderError('Ollama gave JSON that is not an object')
    return answer


def _call(provider, model, system, prompt, json_mode, key):
    if provider == 'ollama':
        return _call_ollama(model, system, prompt, json_mode)
    if provider == 'gemini':
        body = {'systemInstruction': {'parts': [{'text': system}]},
                'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
                'generationConfig': {'temperature': 0.7, **({'responseMimeType': 'application/json'} if json_mode else {})}}
        reply = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                      body, {'x-goog-api-key': key})
        parts = ((reply.get('candidates') or [{}])[0].get('content') or {}).get('parts') or []
        return ''.join(part.get('text', '') for part in parts)
    if provider == 'anthropic':
        reply = _post('https://api.anthropic.com/v1/messages',
                      {'model': model, 'max_tokens': 8000, 'system': system,
                       'messages': [{'role': 'user', 'content': prompt}]},
                      {'x-api-key': key, 'anthropic-version': '2023-06-01'})
        return ''.join(block.get('text', '') for block in reply.get('content', []))
    if provider == 'cloudflare':
        account = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
        if not account:
            raise ProviderError('CLOUDFLARE_ACCOUNT_ID is missing.')
        url = f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions'
    else:
        url = OPENAI_STYLE[provider]
    body = {'model': model, 'temperature': 0.7,
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}]}
    if json_mode and provider in ('groq', 'openai', 'cerebras', 'mistral'):
        body['response_format'] = {'type': 'json_object'}
    reply = _post(url, body, {'Authorization': f'Bearer {key}'})
    choices = reply.get('choices') or []
    text = (choices[0].get('message') or {}).get('content') or '' if choices else ''
    if not text.strip():
        raise ProviderError(f'empty answer: {json.dumps(reply)[:200]}')
    return text


def parse_json(text):
    """Read a JSON object from a model reply, tolerating code fences and stray prose."""
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find('{'), text.rfind('}')
        if start == -1 or end <= start:
            raise
        return json.loads(text[start:end + 1])


MODEL_LISTS = {
    'groq': 'https://api.groq.com/openai/v1/models',
    'openrouter': 'https://openrouter.ai/api/v1/models',
    'gemini': 'https://generativelanguage.googleapis.com/v1beta/models?pageSize=200',
}
_DEAD, _DISCOVERED = set(), {}
_RESTING = {}  # (provider, model) -> time it may be tried again after a quota, rate limit or timeout
REST_SECONDS = 900
answered = {'by': ''}  # the provider that gave the last accepted answer
DAY_LIMIT = re.compile(r'per-day|per day|daily', re.I)  # OpenRouter counts all its free models together


def discover(provider, key):
    """When configured model names stop existing, ask the provider which chat models it has now."""
    if provider in _DISCOVERED or provider not in MODEL_LISTS:
        return _DISCOVERED.get(provider, [])
    headers = {'x-goog-api-key': key} if provider == 'gemini' else {'Authorization': f'Bearer {key}'}
    try:
        request = Request(MODEL_LISTS[provider], headers={'User-Agent': 'creator-autopilot/1.0', **headers})
        listing = _within(40, _fetch, request, 30)
    except Exception:
        _DISCOVERED[provider] = []
        return []
    if provider == 'gemini':
        names = [m['name'].split('/', 1)[1] for m in listing.get('models', [])
                 if 'generateContent' in m.get('supportedGenerationMethods', [])
                 and 'flash' in m['name'] and not re.search(r'image|tts|audio|live|embed|thinking', m['name'])]
    else:
        names = [m['id'] for m in listing.get('data', [])]
        if provider == 'openrouter':
            names = [n for n in names if n.endswith(':free')]
        names = [n for n in names if not re.search(r'whisper|tts|guard|embed|vision|audio|image|prompt', n, re.I)]

    def size(name):  # prefer the biggest models
        found = re.findall(r'(\d+)b', name.lower())
        return max(map(int, found)) if found else 0
    _DISCOVERED[provider] = sorted(names, key=size, reverse=True)[:3]
    return _DISCOVERED[provider]


def available():
    names = [name for name in SETTINGS['ai']['text_chain'] if os.environ.get(KEYS.get(name, '-'), '').strip()]
    only = [n.strip() for n in os.environ.get('AI_ONLY', '').split(',') if n.strip()]  # for tests
    return [n for n in names if n in only] if only else names


def ask(prompt, system='You are a careful assistant.', json_mode=False, check=None, log=print, only=None, repair=None,
        local=None, compact=None):
    """Return the first answer that a provider gives and `check` accepts.

    `local(feedback)` optionally replaces the Ollama call: small CPU models do better when a big
    task is split into smaller calls, so the caller can supply that split.

    `compact` is a shorter version of the prompt for providers whose free limit is too small for the full one
    (settings: ai.max_prompt_chars).

    `check(answer)` returns a list of problems; they are sent back to the next attempt.
    With json_mode the answer is a parsed dict. Raises RuntimeError when every provider failed.
    """
    providers = [p for p in available() if not only or p in only]
    if not providers:
        raise RuntimeError('No AI provider key is configured.')
    failures, feedback = [], ''
    for provider in providers:
        key = os.environ[KEYS[provider]].strip()
        room = SETTINGS['ai'].get('max_prompt_chars', {}).get(provider)
        fits = [p for p in (prompt, compact) if p and (not room or len(system) + len(p) <= room)]
        if not fits:
            failures.append(f'{provider}: prompt too long for its free limit')
            continue  # it would only answer HTTP 413
        models = list(SETTINGS['ai']['models'][provider])
        index = 0
        while index < len(models):
            model = models[index]
            index += 1
            if (provider, model) in _DEAD or _RESTING.get((provider, model), 0) > time.time():
                continue
            if provider == 'ollama' and local:
                if index > 1:
                    break  # the split call chooses its own local models
                model = 'split'
            tries = 3 if provider == 'ollama' and local else 5 if provider == 'ollama' else 4 if provider == 'groq' else 2
            attempt, waits = -1, 0
            while attempt + 1 < tries:
                attempt += 1
                text_prompt = fits[0] + (f'\n\nYour previous answer was rejected. Fix these problems:\n{feedback}'
                                        if feedback else '')
                try:
                    if provider == 'ollama' and local:
                        answer = local(feedback)
                    else:
                        raw = _call(provider, model, system, text_prompt, json_mode, key)
                        if not raw.strip():
                            raise ProviderError('empty answer')
                        answer = parse_json(raw) if json_mode else raw.strip()
                except (ProviderError, json.JSONDecodeError, ValueError) as error:
                    message = str(error)
                    failures.append(f'{provider}/{model}: {message[:160]}')
                    log(f'AI {provider}/{model} failed: {message[:160]}')
                    if provider == 'ollama' and 'setup failed' not in message:
                        continue  # a garbled local answer costs only time: try again
                    if re.search(r'HTTP (404|400).*(model|not found|does not exist|decommission)', message, re.I | re.S):
                        _DEAD.add((provider, model))  # renamed or retired: find what exists now
                        extra = [m for m in discover(provider, key) if m not in models]
                        if extra:
                            log(f'AI {provider}: using current models {extra}')
                            models += extra
                        break
                    if 'Request too large' in message:
                        break  # this prompt only: the model stays free for smaller ones
                    wait = re.search(r'HTTP 429.*try again in (?:(\d+)m(?!s))?([\d.]+)(m?)s', message, re.S)
                    pause = (int(wait[1] or 0) * 60 + float(wait[2]) / (1000 if wait[3] else 1)) if wait else 999
                    if pause <= 65 and waits < 6:  # Groq counts tokens per minute
                        waits, attempt = waits + 1, attempt - 1  # waiting is not a failed try
                        time.sleep(pause + 2)
                        continue
                    if provider == 'openrouter' and 'HTTP 429' in message and DAY_LIMIT.search(message):
                        _RESTING.update({(provider, m): time.time() + REST_SECONDS for m in models})
                        break  # one daily allowance for every free model there
                    if 'quota' in message.lower() or message.startswith('not JSON') or 'exceeded' in message.lower() or 'within' in message:
                        _RESTING[(provider, model)] = time.time() + REST_SECONDS  # spare the next calls the wait
                        break  # daily quota gone or too slow: retrying this model is pointless
                    if re.search(r'HTTP (429|5\d\d)', message) and attempt == 0:
                        time.sleep(8)
                        continue
                    if re.search(r'HTTP 429', message):
                        _RESTING[(provider, model)] = time.time() + REST_SECONDS
                    break
                try:
                    if repair:
                        answer = repair(answer)  # fix small slips locally instead of spending another call
                    problems = check(answer) if check else []
                except Exception as error:  # a malformed answer (wrong types) is a rejection, never a crash
                    problems = [f'The JSON does not have the requested shape ({type(error).__name__}: {error}). '
                                'Follow the requested structure exactly: lists of objects with the named fields.']
                if not problems:
                    log(f'AI answer accepted from {provider}/{model}.')
                    answered['by'] = provider
                    return answer
                feedback = '\n'.join(f'- {item}' for item in problems)
                failures.append(f'{provider}/{model}: rejected ({len(problems)} problems)')
                log(f'AI {provider}/{model} answer rejected: {"; ".join(problems)[:300]}')
    raise RuntimeError('Every AI provider failed: ' + ' | '.join(failures[-8:]))


if __name__ == '__main__':
    import sys
    print('Providers with keys:', ', '.join(available()) or 'none')
    if len(sys.argv) > 1:
        print(ask(' '.join(sys.argv[1:])))
