"""Hand the links the owner sent to the Telegram bot to his own computer. Run logs are public, so the list is
printed only encrypted to the certificate given by whoever starts the run (.github/workflows/saved-links.yml)."""
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import worker_api  # noqa: E402

cert = Path(os.environ['RUNNER_TEMP']) / 'cert.pem'
cert.write_bytes(base64.b64decode(os.environ['CERT']))
links = (worker_api.memory_get('references') or [])[-200:]
sealed = subprocess.run(['openssl', 'smime', '-encrypt', '-aes256', '-binary', '-outform', 'DER', str(cert)],
                        input=json.dumps(links, ensure_ascii=False).encode(), capture_output=True, check=True).stdout
print('SEALED', base64.b64encode(sealed).decode())
