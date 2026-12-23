"""Test only: film an already written pack as an evidence wall. Reports nothing, posts nothing, sends nothing.

Usage: python tools/wall_test.py <pack job id>   (needs WORKER_URL and WORKER_SECRET to read the pack)
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import wall, worker_api  # noqa: E402

pack = worker_api.memory_get(f'pack:{sys.argv[1]}')
if not pack:
    sys.exit(f'No pack for {sys.argv[1]}')
print(pack['topic'], '|', pack['packed']['title'])
Path('out').mkdir(exist_ok=True)
made = wall.assemble('out_wall', pack['beats'], 'out/film.mp4', pack['topic'], pack['facts'], pack['sources'])
print(json.dumps(made, ensure_ascii=False, indent=1))
