"""Keep the cloud nearly empty: delete every finished video/photo copy that is no longer needed.

Runs every hour and right after the owner stops (rejects) an item. A GitHub artifact (the made video or photo
waiting for approval) is deleted when:
- its item was rejected/stopped, held by a check, failed, or already published (publishing also deletes it);
- it is an older version of an item that was made again;
- it is a test or sample, a few hours after it was made (enough time to look at it);
- 24 hours have passed since its publish time (or since it was made, when it has no publish time);
- no item in the Worker knows it any more.
Workflow run logs older than a day, caches unused for 3 days and older duplicate caches are deleted too. Nothing that is still waiting for its post time is touched.
"""
import datetime as dt
import json
import os
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

API = 'https://api.github.com/repos/' + os.environ.get('GITHUB_REPOSITORY', 'Sourav2610/creator-autopilot')
DONE = {'stopped', 'held', 'failed', 'published', 'scheduled'}
TEST_HOURS, KEEP_HOURS, LOG_HOURS, CACHE_HOURS = 3, 24, 24, 72


def log(text):
    print(text, flush=True)


def github(path, method='GET'):
    request = Request(path if path.startswith('http') else API + path, method=method, headers={
        'Authorization': f'Bearer {os.environ["GITHUB_TOKEN"]}', 'Accept': 'application/vnd.github+json',
        'User-Agent': 'creator-autopilot'})
    try:
        with urlopen(request, timeout=60) as response:
            body = response.read()
            return json.loads(body) if body else {}
    except HTTPError as error:
        if error.code == 404:
            return {}
        raise


def jobs():
    url = os.environ['WORKER_URL'].strip().rstrip('/')
    request = Request(f'{url}/jobs', headers={'Authorization': f'Bearer {os.environ["WORKER_SECRET"].strip()}',
                                              'User-Agent': 'creator-autopilot'})
    with urlopen(request, timeout=60) as response:
        return {job['id']: job for job in json.load(response)['jobs']}


def when(text):
    return dt.datetime.fromisoformat(text.replace('Z', '+00:00')) if text else None


def reason(artifact, known, now):
    """Why this artifact should go, or '' to keep it."""
    name = artifact['name']
    job_id = name.split('-', 1)[1] if '-' in name else name
    age = (now - when(artifact['created_at'])).total_seconds() / 3600
    job = known.get(job_id)
    if 'test' in job_id or 'sample' in job_id:
        return f'test, {age:.0f} h old' if age > TEST_HOURS else ''
    if job is None:
        return 'no item knows it' if age > 1 else ''
    if job.get('status') in DONE:
        return f'item {job["status"]}'
    run = (artifact.get('workflow_run') or {}).get('id')
    if job.get('run_id') and run and str(run) != str(job['run_id']):
        return 'older version'
    due = when(job.get('publish_at'))
    if due and now > due + dt.timedelta(hours=KEEP_HOURS):
        return 'a day past its post time'
    if not due and age > KEEP_HOURS:
        return f'{age:.0f} h old'
    return ''


def main():
    now = dt.datetime.now(dt.timezone.utc)
    known = jobs()
    removed = kept = 0
    page = 1
    artifacts = []
    while True:
        batch = github(f'/actions/artifacts?per_page=100&page={page}').get('artifacts', [])
        artifacts += batch
        if len(batch) < 100:
            break
        page += 1
    for artifact in artifacts:
        if artifact.get('expired'):
            continue
        why = reason(artifact, known, now)
        if why:
            github(f'/actions/artifacts/{artifact["id"]}', 'DELETE')
            log(f'deleted {artifact["name"]} ({artifact["size_in_bytes"] / 1e6:.1f} MB): {why}')
            removed += 1
        else:
            kept += 1
            log(f'kept {artifact["name"]} (waiting for approval or its post time)')
    runs = github('/actions/runs?per_page=100&status=completed').get('workflow_runs', [])
    logs = 0
    for run in runs:
        if now - when(run['updated_at']) > dt.timedelta(hours=LOG_HOURS) and str(run['id']) != os.environ.get('GITHUB_RUN_ID'):
            if not any(str(job.get('run_id')) == str(run['id']) and job.get('status') not in DONE for job in known.values()):
                github(f'/actions/runs/{run["id"]}', 'DELETE')
                logs += 1
    # Caches: keep the ones jobs reuse every day (voice tools, Kokoro, pip); drop unused or duplicate ones.
    caches = github('/actions/caches?per_page=100&sort=last_accessed_at&direction=desc').get('actions_caches', [])
    seen, dropped = set(), 0
    for cache in caches:
        idle = now - when(cache['last_accessed_at'])
        family = (cache['key'].rsplit('-', 1)[0], cache.get('ref'))
        if family in seen or idle > dt.timedelta(hours=CACHE_HOURS):
            github(f'/actions/caches/{cache["id"]}', 'DELETE')
            dropped += 1
        seen.add(family)
    log(f'Cleanup: {removed} copies deleted, {kept} kept, {logs} old run logs deleted, {dropped} unused caches deleted')


if __name__ == '__main__':
    sys.exit(main())
