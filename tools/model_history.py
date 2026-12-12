"""Archive only structured public seed outcomes. Never extract or render model text."""
import concurrent.futures
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile

REPO = 'rtl-ai/silicon-arena'
PATH = Path('docs/models.json')


def api(path, binary=False):
    result = subprocess.check_output(['gh', 'api', 'repos/'+REPO+'/actions/'+path], timeout=90)
    return result if binary else json.loads(result)


def parse(log):
    name, via = log['label'].split(' via ', 1)
    if not re.fullmatch(r'[@a-zA-Z0-9._:/-]{2,120}', name):
        raise ValueError('model name')
    provider = 'Cloudflare' if name.startswith('@cf/') else 'OpenRouter'
    if not via.startswith(provider) or not re.fullmatch('[a-f0-9]{64}', log['prompt_sha256']):
        raise ValueError('invalid attribution')
    attempts = []
    for i, a in enumerate(log['attempts'], 1):
        if a['attempt'] != i or a['status'] not in ('proved', 'rejected', 'model_error'):
            raise ValueError('attempt')
        score = a['generic_cells'] if a['status'] == 'proved' else a['status']
        if a['status'] == 'proved' and (type(score) is not int or score <= 0):
            raise ValueError('score')
        attempts.append(score)
    if not 1 <= len(attempts) <= 10:
        raise ValueError('attempt count')
    return dict(model=name, provider=provider, prompt=log['prompt_sha256'], attempts=attempts)


def read(item):
    artifact, run = item
    raw = api('artifacts/%d/zip' % artifact['id'], True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        logs = [i for i in z.infolist() if re.fullmatch(r'(?:\.arena/byo/)?rtl-ai-seed-[\w-]+/log.json|log.json', i.filename)]
        if not logs or len(logs) > 10 or any(i.file_size > 100000 for i in logs):
            raise ValueError(('unexpected log layout', artifact['id'], z.namelist()[:3]))
        return [dict(parse(json.loads(z.read(i))), artifact=artifact['id'], run=run['id'],
                     date=run['created_at'], event=run['event']) for i in logs]


def main():
    old = json.loads(PATH.read_text())['records'] if PATH.exists() else []
    known = {r['artifact'] for r in old}
    jobs = []
    # Index artifacts first, so refresh cost scales with new logs, not all past runs.
    runs = {}
    for page in range(1, 51):
        items = api('artifacts?per_page=100&page=%d' % page)['artifacts']
        if not items:
            break
        for artifact in items:
            if (artifact['id'] in known or artifact['expired'] or
                    not artifact['name'].startswith('seed-rtl-ai-seed-') or artifact['size_in_bytes'] >= 10000000):
                continue
            rid = artifact['workflow_run']['id']
            if rid not in runs:
                runs[rid] = api('runs/%d' % rid)
            run = runs[rid]
            if (run['status'] == 'completed' and run['actor']['login'] == 'rtl-ai'
                    and run['path'] == '.github/workflows/model-seed.yml'
                    and run['event'] in ('schedule', 'workflow_dispatch')
                    and run['head_repository']['full_name'] == REPO):
                jobs.append((artifact, run))
        if len(items) < 100 or all(a['expired'] for a in items):
            break
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        for rows in pool.map(read, jobs):
            old.extend(rows)
    old.sort(key=lambda x: (x['date'], x['artifact'], x['model']), reverse=True)
    PATH.write_text(json.dumps(dict(schema=1, records=old), indent=2)+'\n')
    print(len(old), 'model logs,', len(jobs), 'new artifacts')


if __name__ == '__main__':
    main()
