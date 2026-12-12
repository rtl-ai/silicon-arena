import json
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


if __name__ == '__main__':
    unittest.main()
