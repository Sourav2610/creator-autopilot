"""Send previews straight from cloud jobs to the owner's Telegram chat."""
import json
import mimetypes
import os
from pathlib import Path
import uuid
from urllib.request import Request, urlopen


def _api(method, fields=None, files=None):
    token = os.environ['TELEGRAM_BOT_TOKEN'].strip()
    url = f'https://api.telegram.org/bot{token}/{method}'
    if not files:
        request = Request(url, data=json.dumps(fields or {}).encode(), method='POST',
                          headers={'Content-Type': 'application/json'})
    else:
        boundary = uuid.uuid4().hex
        body = bytearray()
        for name, value in (fields or {}).items():
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
                     f'{value if isinstance(value, str) else json.dumps(value)}\r\n').encode()
        for name, path in files.items():
            path = Path(path)
            kind = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{path.name}"\r\n'
                     f'Content-Type: {kind}\r\n\r\n').encode() + path.read_bytes() + b'\r\n'
        body += f'--{boundary}--\r\n'.encode()
        request = Request(url, data=bytes(body), method='POST',
                          headers={'Content-Type': f'multipart/form-data; boundary={boundary}'})
    with urlopen(request, timeout=300) as response:
        reply = json.load(response)
    if not reply.get('ok'):
        raise RuntimeError(f"Telegram {method} failed: {reply.get('description')}")
    return reply['result']


def owner():
    return int(os.environ['TELEGRAM_OWNER_ID'].strip())


def message(text):
    return _api('sendMessage', {'chat_id': owner(), 'text': text[:4000], 'disable_web_page_preview': True})


def video(path, caption=''):
    """Send a video (Telegram bots may upload up to 50 MB)."""
    return _api('sendVideo', {'chat_id': str(owner()), 'caption': caption[:1000], 'supports_streaming': 'true'},
                {'video': path})


def photo(path, caption=''):
    return _api('sendPhoto', {'chat_id': str(owner()), 'caption': caption[:1000]}, {'photo': path})


def document(path, caption=''):
    return _api('sendDocument', {'chat_id': str(owner()), 'caption': caption[:1000]}, {'document': path})


def audio(path, caption=''):
    return _api('sendAudio', {'chat_id': str(owner()), 'caption': caption[:1000]}, {'audio': path})


def download(file_id, target):
    """Fetch a file the owner sent to the bot (reference photos, voice, clips); bots may read files up to 20 MB."""
    info = _api('getFile', {'file_id': file_id})
    token = os.environ['TELEGRAM_BOT_TOKEN'].strip()
    with urlopen(f'https://api.telegram.org/file/bot{token}/{info["file_path"]}', timeout=120) as response:
        Path(target).write_bytes(response.read())
    return Path(target)
