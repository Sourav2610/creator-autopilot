"""Bug doctor: runs when a job has failed twice.

1. Reads the failed GitHub Actions log.
2. Sorts the failure: temporary (quota, network: will pass by itself), needs the owner (a login or key), or a code bug.
3. For a code bug it asks the AI chain for a minimal fix, applies it, runs every test, and when they pass opens a pull
   request. The owner gets one Telegram tap to merge it; the failed job then runs again with the fix.
Nothing is merged without that tap, so a wrong fix can never reach the live system on its own.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core import ai, telegram, worker_api

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ.get('GITHUB_REPOSITORY', '')
TEMPORARY = re.compile(r'429|quota|RESOURCE_EXHAUSTED|rate.?limit|timed? ?out|Temporary failure|Connection (reset|refused)|'
                       r'HTTP 5\d\d|50[234]|Service Unavailable|Not enough reliable sources', re.I)
OWNER = {
    r'not connected yet|invalid_grant|Token has been expired or revoked':
        'YouTube login expire ho gaya. Bot ko /connect youtube bhejo (Google Cloud mein OAuth app "In production" '
        'rakhna, warna har 7 din mein expire hota hai).',
    r'Missing secrets|must be set|KeyError: .(IG_|TAVILY|YT_)':
        'Koi GitHub secret missing hai. Error mein naam dekho aur SETUP.md ke us step se daalo.',
    r'OAuthException|Invalid OAuth access token|Error validating access token':
        'Instagram token expire/galat hai. SETUP.md ka Instagram token step dobara karo.',
}


def gh(path, raw=False):
    request = Request(f'https://api.github.com/repos/{REPO}/{path}', headers={
        'Authorization': f'Bearer {os.environ["GITHUB_TOKEN"]}', 'Accept': 'application/vnd.github+json',
        'User-Agent': 'creator-autopilot'})
    try:
        with urlopen(request, timeout=60) as response:
            data = response.read()
    except HTTPError as error:
        # Logs answer with a redirect to signed storage, which refuses the GitHub token: follow it bare.
        if error.code != 401 or not error.url or 'api.github.com' in error.url:
            raise
        with urlopen(Request(error.url, headers={'User-Agent': 'creator-autopilot'}), timeout=60) as response:
            data = response.read()
    return data.decode('utf-8', 'replace') if raw else json.loads(data)


def failed_log(target):
    runs = gh('actions/runs?status=failure&per_page=40')['workflow_runs']
    run = next((r for r in runs if target in (r.get('display_title') or '')), None)
    if not run:
        return '', ''
    jobs = gh(f'actions/runs/{run["id"]}/jobs')['jobs']
    job = next((j for j in jobs if j.get('conclusion') == 'failure'), jobs[0])
    log = gh(f'actions/jobs/{job["id"]}/logs', raw=True)
    lines = [re.sub(r'^\S+Z ', '', line) for line in log.splitlines()]
    return run['html_url'], '\n'.join(lines[-160:])


def source_context(log):
    """Repository files named in the traceback, with the lines around each mention."""
    parts, seen = [], set()
    for path, number in re.findall(r'File "[^"]*?/(?:creator-autopilot/)+([\w/]+\.py)", line (\d+)', log):
        file = ROOT / path
        if not file.exists() or path in seen:
            continue
        seen.add(path)
        lines = file.read_text(encoding='utf-8').splitlines()
        n = int(number)
        start, end = max(0, n - 45), min(len(lines), n + 45)
        parts.append(f'### {path} (lines {start + 1}-{end})\n' + '\n'.join(lines[start:end]))
    return '\n\n'.join(parts[-3:]), sorted(seen)


def tests_pass():
    checks = [[sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-q'],
              [sys.executable, '-m', 'compileall', '-q', 'core', 'youtube', 'instagram', 'audit']]
    checks.append(['node', '--test', 'worker/test/'])
    for command in checks:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        if result.returncode:
            return False, (result.stdout + result.stderr)[-800:]
    return True, ''


def propose_fix(target, log, context):
    def check(answer):
        problems = []
        for edit in answer.get('edits') or []:
            file = ROOT / str(edit.get('file', ''))
            if not file.exists() or 'tests/' in str(edit.get('file')):
                problems.append(f'{edit.get("file")}: not an editable file of this repository.')
            elif file.read_text(encoding='utf-8').count(edit.get('old', '\0')) != 1:
                problems.append(f'{edit["file"]}: "old" must be copied exactly and occur once.')
        return problems
    return ai.ask(
        f'A cloud job ({target}) of a Python video-automation repository failed. Find the bug and give the smallest '
        'safe fix. Never weaken safety checks (fact checks, owner-face lock, approvals) and never edit tests.\n\n'
        f'Log tail:\n{log[-6000:]}\n\nCode:\n{context}\n\n'
        'Return JSON {"diagnosis": one Hinglish line, "edits": [{"file": "path/in/repo.py", "old": exact current text, '
        '"new": replacement}] or [] if the cause is not in this code}', json_mode=True, check=check)


def open_pr(target, answer, files):
    branch = f'fix/{target}'[:60]
    run = lambda *args: subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True)
    run('git', 'config', 'user.name', 'creator-autopilot-doctor')
    run('git', 'config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    run('git', 'checkout', '-b', branch)
    run('git', 'commit', '-am', f'Doctor: fix {target}\n\n{answer["diagnosis"]}')
    run('git', 'push', '-f', 'origin', branch)
    try:
        url = run('gh', 'pr', 'create', '--head', branch, '--title', f'Doctor fix: {target}', '--body',
                  f'{answer["diagnosis"]}\n\nFiles: {", ".join(files)}\nAll tests passed on this branch.').stdout.strip()
    except subprocess.CalledProcessError:  # repository setting "Allow GitHub Actions to create pull requests" is off
        return 0, f'https://github.com/{REPO}/compare/main...{branch}?expand=1'
    return int(url.rstrip('/').split('/')[-1]), url


def main():
    job = json.loads(os.environ.get('PAYLOAD') or '{}')
    me, target, message = os.environ.get('JOB', 'doctor'), job.get('target', ''), job.get('message', '')
    url, log = failed_log(target)
    text = f'{message}\n{log}'
    for pattern, advice in OWNER.items():
        if re.search(pattern, text, re.I):
            telegram.message(f'🩺 {target}: {advice}\nLog: {url}')
            return worker_api.report(me, 'done', 'owner action needed')
    if TEMPORARY.search(text):
        telegram.message(f'🩺 {target}: temporary problem (AI/source quota ya network). Code theek hai; '
                         f'agle schedule pe apne aap chalega.\nLog: {url}')
        return worker_api.report(me, 'done', 'temporary')
    context, files = source_context(log)
    if not context:
        telegram.message(f'🩺 {target}: error code ke bahar ka hai, fix nahi bana.\n{message[:300]}\nLog: {url}')
        return worker_api.report(me, 'done', 'no code context')
    answer = propose_fix(target, log, context)
    if not answer.get('edits'):
        telegram.message(f'🩺 {target}: {answer.get("diagnosis", "")}\nCode fix ki zaroorat nahi lagi.\nLog: {url}')
        return worker_api.report(me, 'done', 'no edits')
    for edit in answer['edits']:
        file = ROOT / edit['file']
        file.write_text(file.read_text(encoding='utf-8').replace(edit['old'], edit['new'], 1), encoding='utf-8')
    ok, output = tests_pass()
    if not ok:
        subprocess.run(['git', 'checkout', '--', '.'], cwd=ROOT)
        telegram.message(f'🩺 {target}: {answer["diagnosis"]}\nFix try kiya par tests fail hue, isliye nahi lagaya. '
                         f'Main isse dekhunga.\nLog: {url}')
        return worker_api.report(me, 'done', 'fix failed tests')
    number, pr_url = open_pr(target, answer, [e['file'] for e in answer['edits']])
    if not number:
        telegram.message(f'🩺 {target}: {answer["diagnosis"]}\nTested fix taiyaar hai. Ise lagane ke liye ye link '
                         f'khol ke "Create pull request" phir "Merge" dabao:\n{pr_url}')
        return worker_api.report(me, 'done', 'fix branch pushed')
    worker_api.report(me, 'fix_ready', answer['diagnosis'], pr=number, pr_url=pr_url, target=target)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        telegram.message(f'🩺 Doctor khud fail: {type(error).__name__}: {str(error)[:300]}')
        raise
