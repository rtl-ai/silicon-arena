from contextlib import redirect_stdout
from io import StringIO
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import arena_queue as queue
import model_history as history
import update_leaderboard as board


class AutomationTests(unittest.TestCase):
    def test_exact_connector_review(self):
        sha = 'c' * 40
        r = dict(commit_sha=sha, status='completed', has_any_findings=False, has_unresolved_findings=False)
        def comment(**changes):
            body = '<!-- codex-pull-request-review-summary -->\n' + queue.MARK
            body += json.dumps({'code_review': dict(r, **changes)}) + ' -->'
            return dict(user=dict(id=queue.BOT, type='Bot'), body=body)
        self.assertTrue(queue.clean([comment()], sha))
        for bad in [comment(status='running'), comment(has_any_findings=True),
                    comment(has_unresolved_findings=None), comment(commit_sha='a'*40)]:
            self.assertFalse(queue.clean([comment(), bad], sha))
        self.assertFalse(queue.clean([dict(comment(), user=dict(id=1, type='User'))], sha))
        self.assertFalse(queue.clean([dict(comment(), body=comment()['body'][:91])], sha))

    def test_latest_decisive_review_per_reviewer(self):
        def review(i, reviewer, state):
            return dict(id=i, user=dict(id=reviewer), state=state)
        old = review(1, 1, 'CHANGES_REQUESTED')
        approve = review(2, 1, 'APPROVED')
        self.assertFalse(queue.changes_requested([approve, old]))
        self.assertTrue(queue.changes_requested([old, review(2, 1, 'COMMENTED')]))
        self.assertTrue(queue.changes_requested([old, approve, review(3, 2, 'CHANGES_REQUESTED')]))
        self.assertFalse(queue.changes_requested([review(1, 1, 'DISMISSED')]))

    def test_ranked_notes_exclude_unverified_prose(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'docs').mkdir()
            (root/'docs/leaderboard.json').write_text(json.dumps({'records':[{'path':'submissions/a/dot8.sv'}]}))
            for name in ('a','b'):
                folder=root/'submissions'/name
                folder.mkdir(parents=True)
                (folder/'SUBMISSION.md').write_text('Unverified prose')
            import importlib.util
            if importlib.util.find_spec('yaml') is None:
                self.skipTest('metadata check needs PyYAML')
            import check_challenge_standard as standard
            with patch.object(standard, 'ROOT', root):
                self.assertEqual(standard.notes(True), [root/'submissions/a/SUBMISSION.md'])
                self.assertEqual(len(standard.notes(False)), 2)

    def test_scope(self):
        pr = dict(state='open', draft=False, base=dict(ref='main', repo=dict(full_name=board.REPO)),
                  author_association='NONE', changed_files=2, user=dict(type='User', login='contributor'))
        files = [dict(filename='submissions/test/'+f, status='added') for f in ('dot8.sv','SUBMISSION.md')]
        self.assertTrue(queue.candidate(pr, files))
        self.assertTrue(queue.candidate(dict(pr, changed_files=1), files[:1]))
        for change in (dict(draft=True), dict(changed_files=3), dict(author_association='OWNER')):
            self.assertFalse(queue.candidate(dict(pr, **change), files))
        for change in (dict(status='modified'), dict(filename='tools/x'), dict(filename='submissions/x/SUBMISSION.md')):
            self.assertFalse(queue.candidate(pr, [files[0],dict(files[1], **change)]))

    def test_declarations(self):
        self.assertEqual(board.declarations('Discovery: Search\nModel: Some AI 2.1'),
                         dict(discovery='Search', model='Some AI 2.1 (self-reported)'))
        self.assertEqual(board.declarations('Discovery: https://example.com\nModel: [fake](url)'), {})

    def test_metadata_preserves_prose(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(board, 'ROOT', Path(tmp)):
            r = dict(path='submissions/test/dot8.sv', author='a', pr=7, cells=99,
                     merged_at='2026-12-01T00:00:00Z', ci_run=10)
            note = board.ROOT/'submissions/test/SUBMISSION.md'
            note.parent.mkdir(parents=True)
            note.write_bytes(b'Original\n')
            board.complete_notes([r])
            first = note.read_bytes()
            self.assertTrue(first.endswith(b'Original\n'))
            self.assertIn(b'value: 99',first)
            board.complete_notes([r])
            self.assertEqual(first,note.read_bytes())

    def test_history_omits_answer_and_error_text(self):
        log = dict(label='@cf/test via Cloudflare Workers AI', prompt_sha256='a'*64,
                   attempts=[dict(attempt=1,status='rejected',reason='private'),
                             dict(attempt=2,status='proved',generic_cells=100),
                             dict(attempt=3,status='model_error',reason='private')])
        result = history.parse(log)
        self.assertEqual(result['attempts'], ['rejected',100,'model_error'])
        self.assertNotIn('private',json.dumps(result))
        log['attempts'][1]['generic_cells'] = True
        with self.assertRaises(ValueError):
            history.parse(log)


class QueueDelivery(unittest.TestCase):
    def setUp(self):
        self.sha = 'a' * 40
        self.pr = dict(state='open', number=77, draft=False, head=dict(sha=self.sha),
                       base=dict(ref='main', repo=dict(full_name=board.REPO)), author_association='NONE',
                       changed_files=1, user=dict(type='User', login='contributor'),
                       updated_at='2026-01-01T00:00:00Z', mergeable=True, mergeable_state='clean')
        self.files = [dict(filename='submissions/sample/dot8.sv', status='added')]

    def read(self, path):
        return {'/pulls/77': self.pr, '/pulls/77/files': self.files}[path]

    def summary(self, head, state, findings=False):
        rev = dict(commit_sha=head, status=state, has_any_findings=findings, has_unresolved_findings=findings)
        return dict(user=dict(id=queue.BOT, type='Bot', login='connector[bot]'),
                    body=queue.PREFIX + json.dumps({'code_review': rev}) + ' -->')

    def test_scan_reports_missing_reviews_without_writing_to_github(self):
        sha = self.sha
        marker = '<!-- arena-review-' + sha + ' -->'
        bot = dict(user=dict(id=1, login='github-actions[bot]', type='Bot'),
                   body='private-text\n' + marker, created_at='2026-01-01T00:00:00Z')
        owner = dict(bot, user=dict(id=2, login='rtl-ai', type='User'))
        spoof = dict(self.summary(sha, 'completed'), user=dict(id=3, type='User', login='other'))
        cases = [(179, [], False), (180, [], True), (180, [spoof], True),
                 (179, [bot], False), (180, [bot], True), (3600, [bot, owner], False),
                 (3600, [self.summary(sha, 'running')], False),
                 (3600, [self.summary(sha, 'completed', findings=True)], False),
                 (3600, [self.summary('b'*40, 'completed')], True)]
        for age, comments, warn in cases:
            with self.subTest(age=age, warn=warn), tempfile.TemporaryDirectory() as tmp:
                report = Path(tmp) / 'summary'
                report.write_text('Existing summary\n')
                out = StringIO()
                with patch.object(board, 'api', side_effect=[[self.pr], comments]), \
                        patch.object(queue, 'request', side_effect=self.read), \
                        patch.object(queue.time, 'time', return_value=1767225600 + age), \
                        patch.object(queue.subprocess, 'run') as dispatch, \
                        patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(report)), \
                        patch.object(sys, 'argv', ['arena_queue.py', 'scan']), redirect_stdout(out):
                    queue.run()
                    dispatch.assert_not_called()
                body = report.read_text()
                self.assertTrue(body.startswith('Existing summary\n'))
                self.assertEqual('::warning' in out.getvalue(), warn)
                self.assertEqual('https://github.com/rtl-ai/silicon-arena/pull/77' in body, warn)
                self.assertEqual(sha in body, warn)
                self.assertNotIn('private-text', body + out.getvalue())

    def test_scan_dispatches_trusted_judge_only_for_clean_current_head(self):
        comments = [self.summary(self.sha, 'completed')]
        changes = [dict(id=4, user=dict(id=5), state='CHANGES_REQUESTED')]
        with patch.object(board, 'api', side_effect=[[self.pr], comments, changes, [self.pr], comments, []]), \
                patch.object(queue, 'request', side_effect=self.read), \
                patch.object(queue.subprocess, 'run') as dispatch, \
                patch.object(sys, 'argv', ['arena_queue.py', 'scan']):
            queue.run()
            dispatch.assert_not_called()
            queue.run()
            dispatch.assert_called_once_with(
                ['gh', 'workflow', 'run', 'fast-judge.yml', '--ref', 'main',
                 '-f', 'pr_number=77', '-f', 'head_sha='+self.sha, '-f', 'accept_reviewed=true'], check=True)

    def test_delivery_contract(self):
        import yaml
        spec = yaml.load((board.ROOT/'.github/workflows/arena-queue.yml').read_text(), Loader=yaml.BaseLoader)
        triggers = spec['on']
        scan = spec['jobs']['scan']
        self.assertEqual(scan['permissions']['pull-requests'], 'read')
        self.assertEqual(scan['permissions']['issues'], 'read')
        self.assertIn('completed', triggers['workflow_run']['types'])
        self.assertEqual(triggers['workflow_run']['workflows'], ['Fast RTL judge (provisional)'])
        self.assertEqual(set(triggers['issue_comment']['types']), {'created', 'edited'})
        self.assertIn('schedule', triggers)
        self.assertIn('workflow_dispatch', triggers)

    def test_owner_retry_once_per_head_after_unanswered_bot(self):
        sha = 'a'*40
        marker = '<!-- arena-review-' + sha + ' -->'
        bot = dict(user=dict(login='github-actions[bot]', type='Bot'), body='@codex review\n\n'+marker,
                   created_at='2026-01-01T00:00:00Z')
        owner = dict(bot, user=dict(login='rtl-ai', type='User'))
        now = 1767225600
        updated = '2026-01-01T00:02:00Z'
        self.assertFalse(queue.needs_retry([bot], sha, now+179, updated))
        self.assertTrue(queue.needs_retry([bot], sha, now+180, updated))
        self.assertFalse(queue.needs_retry([bot, owner], sha, now+200, updated))
        self.assertFalse(queue.needs_retry([bot], 'b'*40, now+200, updated))
        self.assertTrue(queue.needs_retry([bot], 'b'*40, now+300, updated))
        for state in ('running', 'completed'):
            summary = dict(user=dict(id=queue.BOT, type='Bot'),
                           body=queue.PREFIX + json.dumps({'code_review':dict(commit_sha=sha,status=state)})+' -->')
            self.assertFalse(queue.needs_retry([bot, summary], sha, now+200, updated))

    def test_relay_requires_owner(self):
        with patch.object(queue, 'request', return_value=dict(login='other')), \
                patch.object(sys, 'argv', ['arena_queue.py', 'relay']), \
                self.assertRaisesRegex(ValueError, 'owner login required'):
            queue.run()

    def test_relay_only_posts_review_for_eligible_submission(self):
        sha, pr = self.sha, self.pr
        comments = []
        def api(url):
            return [pr] if '/pulls?' in url else comments
        def github(path, **data):
            if path == '/user':
                return dict(login='rtl-ai')
            if not data:
                return self.read(path)
            self.assertEqual(path, '/issues/77/comments')
            comments.append(dict(user=dict(login='rtl-ai', id=123, type='User'), **data))
        with patch.object(board, 'api', api), patch.object(queue, 'request', github), \
                patch.object(queue.time, 'time', return_value=1767225600 + 180) as now, \
                patch.object(sys, 'argv', ['arena_queue.py','relay']):
            pr['draft'] = True
            queue.run()
            self.assertEqual(comments, [])
            pr['draft'] = False
            now.return_value -= 1
            queue.run()
            self.assertEqual(comments, [])
            now.return_value += 1
            queue.run()
            queue.run()
            self.assertEqual(len(comments), 1)
            self.assertEqual(comments[0]['body'], '@codex review\n\n<!-- arena-review-' + sha + ' -->')


if __name__ == '__main__':
    unittest.main()
