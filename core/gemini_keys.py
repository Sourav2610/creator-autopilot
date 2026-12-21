"""Several free Gemini API keys, used one after another: when a key's free quota is spent (HTTP 429), the same
request goes again with the next key, and later requests in this run start with a key that still has quota.

Keys: GEMINI_API_KEY, GEMINI_API_KEY_2, GEMINI_API_KEY_3 (GitHub secrets). Installed for every urllib request when
`core` is imported, so each Gemini call in the code gets it without changes.
"""
import os
import urllib.request

HOST = 'generativelanguage.googleapis.com'
NAMES = ('GEMINI_API_KEY', 'GEMINI_API_KEY_2', 'GEMINI_API_KEY_3')
_SPENT = set()


def keys():
    return [k for k in (os.environ.get(n, '').strip() for n in NAMES) if k]


def _fresh():
    return next((k for k in keys() if k not in _SPENT), None)


class _Rotate(urllib.request.BaseHandler):
    handler_order = 400

    def https_request(self, request):
        if HOST in request.host and request.get_header('X-goog-api-key') in _SPENT:
            fresh = _fresh()
            if fresh:
                request.add_header('X-goog-api-key', fresh)
        return request

    def http_error_429(self, request, fp, code, msg, headers):
        if HOST not in request.host:
            return None
        _SPENT.add(request.get_header('X-goog-api-key'))
        fresh = _fresh()
        if not fresh:
            return None  # every key is spent: the caller sees the 429 as before
        fp.close()
        again = urllib.request.Request(request.full_url, data=request.data, method=request.get_method(),
                                       headers={**dict(request.header_items()), 'X-goog-api-key': fresh})
        return self.parent.open(again, timeout=request.timeout)


def install():
    if not os.environ.get('GEMINI_API_KEY', '').strip() and keys():
        os.environ['GEMINI_API_KEY'] = keys()[0]  # code that only checks the first name still finds a key
    if len(keys()) > 1:
        urllib.request.install_opener(urllib.request.build_opener(_Rotate()))
