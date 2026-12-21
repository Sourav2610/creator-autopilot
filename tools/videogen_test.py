"""Test: one ~30 s Hindi video from a script with VideoGen (owner's key, free-plan credits, ~100 per run).
Stock footage style, auto export; the video is downloaded to videogen-test/videogen.mp4. Nothing is published.
Run by .github/workflows/videogen-test.yml. Logs show only status, ids and errors, never account details.
"""
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

KEY = os.environ.get('VIDEOGEN', '').strip()
OUT = Path(os.environ.get('OUT', 'videogen-test'))
API = 'https://api.videogen.io/v1'
SCRIPT = ('ओडिशा के समुद्र तट पर खड़ा कोणार्क का सूर्य मंदिर, सात सौ साल से ज़्यादा पुराना है। '
          'पूरा मंदिर एक विशाल रथ की तरह बनाया गया है, जिसमें पत्थर के चौबीस पहिए हैं और सात घोड़े। '
          'कहा जाता है कि इन पहियों की परछाई देखकर लोग समय का अंदाज़ा लगाते थे। '
          'आज यह यूनेस्को की विश्व धरोहर है, और हर साल लाखों लोग इसे देखने आते हैं।')


def call(method, path, body=None):
    request = Request(API + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                      headers={'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/json',
                               'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=120) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, error.read(2000).decode('utf-8', 'replace')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not KEY:
        print('VIDEOGEN key is not set')
        return 1
    status, run = call('POST', '/workflows/script-to-video',
                       {'script': SCRIPT, 'visualStyle': {'type': 'STOCK'}, 'autoExport': True})
    print('create:', status, run if not isinstance(run, dict) else {k: run.get(k) for k in ('workflowRunId', 'projectId')})
    if status not in (200, 201, 202) or not isinstance(run, dict):
        return 1
    started = time.time()
    while time.time() - started < 1800:
        time.sleep(15)
        status, state = call('GET', f"/workflows/runs/{run['workflowRunId']}")
        if not isinstance(state, dict):
            print('poll:', status, state)
            continue
        print(f"{round(time.time() - started)}s:", state.get('status'), {k: v for k, v in state.items()
                                                                       if k not in ('downloadUrl', 'status')} if state.get('status') in ('failed', 'cancelled') else '')
        if state.get('status') in ('succeeded', 'failed', 'cancelled'):
            url = state.get('downloadUrl') or (state.get('result') or {}).get('downloadUrl') or (state.get('output') or {}).get('downloadUrl')
            print('fields:', sorted(state))
            if url:
                with urlopen(url, timeout=600) as response:
                    (OUT / 'videogen.mp4').write_bytes(response.read())
                print('downloaded', (OUT / 'videogen.mp4').stat().st_size, 'bytes in', round(time.time() - started), 's')
                return 0
            print('no download link:', json.dumps(state)[:1500])
            return 1
    print('still not done after 30 minutes')
    return 1


if __name__ == '__main__':
    sys.exit(main())
