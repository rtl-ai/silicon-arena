"""Owner-approved submission-only queue. Never check out or execute PR contents."""
import json
import os
import subprocess
import sys
import time
import update_leaderboard as board

ROOT = 'repos/' + board.REPO
BOT = 199175422
MARK = '<!-- codex-review-state:v1 '


def request(path, **data):
    args = ['gh', 'api', ROOT + path]
    for key, value in data.items():
        args += ['-f', key + '=' + value]
    return json.loads(subprocess.check_output(args, timeout=45))


def clean(comments, sha):
    for c in reversed(comments):
        user = c['user']
        body = c.get('body') or ''
        if (user['id'] != BOT or user['type'] != 'Bot'
                or not body.startswith('<!-- codex-pull-request-review-summary -->\n' + MARK)):
            continue
        try:
            review = json.loads(body.split(MARK, 1)[1].split(' -->', 1)[0])['code_review']
            if not isinstance(review, dict) or not {'commit_sha', 'status', 'has_any_findings', 'has_unresolved_findings'} <= review.keys():
                return False
        except (ValueError, KeyError, TypeError):
            return False
        return (review['commit_sha'] == sha and review['status'] == 'completed'
                and review['has_any_findings'] is False and review['has_unresolved_findings'] is False)
    return False


def candidate(pr, files):
    if (pr['state'] != 'open' or pr['draft'] or pr['base']['ref'] != 'arena-e2e-1212'
            or pr['base']['repo']['full_name'] != board.REPO or pr['changed_files'] != len(files)
            or pr['author_association'] != 'OWNER'
            or pr['head']['repo']['full_name'] != board.REPO
            or pr['head']['ref'] != 'arena-fixture-1212'
            or [f['filename'] for f in files] != ['submissions/test-only-1212/dot8.sv']
            or pr['user']['type'] != 'User' or pr['user']['login'].lower() != 'rtl-ai'
            or len(files) not in (1, 2) or any(f['status'] != 'added' for f in files)):
        return False
    paths = {f['filename'] for f in files}
    rtl = [p for p in paths if board.PATH.fullmatch(p)]
    return len(rtl) == 1 and paths <= {rtl[0], rtl[0][:-7] + 'SUBMISSION.md'}


def changes_requested(reviews):
    """A later approval supersedes that reviewer's prior change request."""
    states = {}
    for r in sorted(reviews, key=lambda item: (item.get('submitted_at') or '', item['id'])):
        if r['state'] in ('APPROVED', 'CHANGES_REQUESTED'):
            reviewer = (r.get('user') or {}).get('id')
            if reviewer is None:
                return True
            states[reviewer] = r['state']
    return 'CHANGES_REQUESTED' in states.values()


def ready(n, sha, notify=False):
    path = '/pulls/%d' % n
    pr = request(path)
    if pr.get('mergeable_state') == 'unknown':
        time.sleep(2)
        pr = request(path)
    if pr['head']['sha'] != sha or pr['changed_files'] not in (1, 2):
        return False
    files = request(path + '/files')
    if not candidate(pr, files):
        return False
    comments = board.api(ROOT + '/issues/%d/comments?per_page=100' % n)
    if not clean(comments, sha):
        marker = '<!-- arena-review-' + sha + ' -->'
        if notify and not any(c['user']['login'] == 'github-actions[bot]' and marker in c['body']
                              for c in comments):
            request('/issues/%d/comments' % n, body='@codex review\n\n' + marker)
        return False
    reviews = board.api(ROOT + path + '/reviews?per_page=100')
    if changes_requested(reviews):
        return False
    if pr['mergeable'] is not True or pr['mergeable_state'] not in ('clean', 'unstable'):
        return False
    if pr['mergeable_state'] == 'clean':
        return True
    # Fork approvals block provisional CI. Only the isolated main run can replace it.
    suites = request('/commits/' + sha + '/check-suites')
    checks = suites['check_suites']
    if not checks or suites['total_count'] != len(checks):
        return False
    status = request('/commits/' + sha + '/status')
    return (status['total_count'] == 0 and
            all(c['status'] == 'completed' and
                (c['conclusion'] == 'success' or
                 (c['conclusion'] == 'action_required' and c['app']['slug'] == 'github-actions'))
                for c in checks))


def run():
    if sys.argv[1] == 'scan':
        for pr in board.api(ROOT + '/pulls?state=open&base=arena-e2e-1212&per_page=100'):
            n, sha = pr['number'], pr['head']['sha']
            if pr['draft'] or pr['user']['login'] != 'rtl-ai' or pr['user']['type'] != 'User':
                continue
            if ready(n, sha, True):
                print('Dispatching reviewed PR', n, sha)
                subprocess.run(['gh', 'workflow', 'run', 'fast-judge.yml', '--ref', 'arena-e2e-1212',
                                '-f', 'pr_number='+str(n), '-f', 'head_sha='+sha,
                                '-f', 'accept_reviewed=true'], check=True)
        return
    n, sha = int(os.environ['PR_NUMBER']), os.environ['HEAD_SHA']
    board.require(sys.argv[1] == 'accept' and board.SHA.fullmatch(sha), 'invalid target')
    board.require(ready(n, sha), 'not clean or review stale')
    board.require(request('/commits/arena-e2e-1212')['sha'] == os.environ['GITHUB_SHA'], 'base advanced, retry')
    subprocess.run(['gh', 'pr', 'merge', str(n), '--squash', '--match-head-commit', sha], check=True)
    board.require(request('/pulls/%d' % n)['merged'], 'merge pending')
    subprocess.run(['gh', 'workflow', 'run', 'arena-board.yml', '--ref', 'arena-e2e-1212'], check=True)


if __name__ == '__main__':
    run()
