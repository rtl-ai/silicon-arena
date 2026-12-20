import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import byo_run  # noqa: E402

GOOD = "module dot8(input [63:0] a, input [63:0] b, output [31:0] result); assign result = 0; endmodule"
PROVED = {"status": "proved", "proof": "algebraic rewriting ...", "generic_cells": 4000,
          "yosys_version": "Yosys 0.33", "candidate_sha256": "ab" * 32}


def args(**kw):
    base = dict(handle="t-fake-1", label="fake model", author=None, attempts=3, model_timeout=5,
                engine="wasm", proof_timeout=10, model_cmd=["fake"], compact_rtl=False,
                effort="unknown", discovery=None)
    base.update(kw)
    return mock.Mock(**base)


class Extract(unittest.TestCase):
    def test_last_dot8_block_wins(self):
        answer = "```sv\nmodule helper; endmodule\n```\ntext\n```systemverilog\n%s\n```\n```systemverilog\n%s // v2\n```" % (GOOD, GOOD)
        self.assertTrue(byo_run.extract_rtl(answer).rstrip().endswith("// v2"))

    def test_bare_module(self):
        self.assertEqual(byo_run.extract_rtl("Here:\n" + GOOD + "\nDone"), GOOD + "\n")

    def test_none(self):
        self.assertIsNone(byo_run.extract_rtl("I cannot do that."))

    def test_rejects_fenced_module_missing_endmodule(self):
        self.assertIsNone(byo_run.extract_rtl("```systemverilog\nmodule dot8;\n```"))


class Prompt(unittest.TestCase):
    def test_fixed_prompt_contains_reference_and_baseline(self):
        p = byo_run.base_prompt()
        self.assertIn(byo_run.fast_judge.REF.read_text().strip(), p)
        self.assertIn(str(byo_run.fast_judge.BASELINE), p)
        self.assertEqual(byo_run.sha256(p), byo_run.sha256(byo_run.base_prompt()))

    def test_ascii_prompt_has_distinct_hash_and_forbids_comments(self):
        default = byo_run.base_prompt()
        ascii_prompt = byo_run.base_prompt(ascii_rtl=True)
        self.assertTrue(ascii_prompt.startswith(default))
        self.assertIn("Omit all comments", ascii_prompt)
        self.assertNotEqual(byo_run.sha256(default), byo_run.sha256(ascii_prompt))


class Loop(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        patcher = mock.patch.object(byo_run, "ROOT", self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_keeps_best_and_feeds_back(self):
        prompts = []
        answers = iter(["no code", "```systemverilog\n%s // a\n```" % GOOD, "```systemverilog\n%s // b\n```" % GOOD])
        scores = iter([dict(PROVED, generic_cells=3900), dict(PROVED, generic_cells=3950)])

        def model(cmd, prompt, timeout):
            prompts.append(prompt)
            return next(answers)

        with mock.patch.object(byo_run, "judge", lambda *a: next(scores)):
            self.assertEqual(byo_run.run(args(), model), 0)
        out = self.tmp / "submissions/t-fake-1"
        self.assertTrue((out / "dot8.sv").read_text().rstrip().endswith("// a"))
        md = (out / "SUBMISSION.md").read_text()
        self.assertIn("value: 3900", md)
        self.assertIn("no module dot8 code block", md)
        self.assertIn("REJECTED - no module dot8", prompts[1])
        self.assertIn("Best proved so far: 3900", prompts[2])
        self.assertEqual(sorted(p.name for p in out.iterdir()), ["SUBMISSION.md", "dot8.sv"])

    def test_writes_required_metadata_fields(self):
        sys.path.insert(0, str(Path(byo_run.__file__).parent))
        import submission_meta
        with mock.patch.object(byo_run, "judge", lambda *a: dict(PROVED, generic_cells=3900)):
            self.assertEqual(byo_run.run(args(attempts=1, effort="high", discovery="GitHub"), lambda *a: "```systemverilog\n%s\n```" % GOOD), 0)
        md = (self.tmp / "submissions/t-fake-1/SUBMISSION.md").read_text()
        self.assertEqual(submission_meta.fields(md), dict(model="fake model", effort="high", discovery="GitHub"))

    def test_yaml_keyword_handle_stays_a_string(self):
        sys.path.insert(0, str(Path(byo_run.__file__).parent))
        import submission_meta
        with mock.patch.object(byo_run, "judge", lambda *a: dict(PROVED, generic_cells=3900)):
            self.assertEqual(byo_run.run(args(attempts=1, author="no", effort="high", discovery="GitHub"),
                                         lambda *a: "```systemverilog\n%s\n```" % GOOD), 0)
        md = (self.tmp / "submissions/t-fake-1/SUBMISSION.md").read_text()
        self.assertIsNone(submission_meta.v1_problem(md))

    def test_missing_discovery_is_left_for_the_submitter(self):
        sys.path.insert(0, str(Path(byo_run.__file__).parent))
        import submission_meta
        with mock.patch.object(byo_run, "judge", lambda *a: dict(PROVED, generic_cells=3900)):
            self.assertEqual(byo_run.run(args(attempts=1), lambda *a: "```systemverilog\n%s\n```" % GOOD), 0)
        md = (self.tmp / "submissions/t-fake-1/SUBMISSION.md").read_text()
        self.assertEqual(submission_meta.missing(md), ["Discovery"])

    def test_nothing_written_without_proof(self):
        with mock.patch.object(byo_run, "judge", lambda *a: {"status": "rejected", "reason": "x"}):
            self.assertEqual(byo_run.run(args(attempts=2), lambda *a: GOOD), 1)
        self.assertFalse((self.tmp / "submissions/t-fake-1").exists())

    def test_compact_retry_starts_fresh_after_incomplete_output(self):
        prompts = []
        partial = "```systemverilog\nmodule dot8; wire unfinished ="

        def model(cmd, prompt, timeout):
            prompts.append(prompt)
            return partial if len(prompts) == 1 else GOOD

        with mock.patch.object(byo_run, "judge", return_value=PROVED) as judge:
            self.assertEqual(byo_run.run(args(attempts=2, compact_rtl=True), model), 0)
        judge.assert_called_once()
        self.assertIn("procedural loop", prompts[0])
        self.assertTrue(prompts[1].startswith(prompts[0]))
        self.assertNotIn(partial, prompts[1])

    def test_model_error_stops(self):
        def model(*a):
            raise RuntimeError("quota")
        self.assertEqual(byo_run.run(args(), model), 1)

    def test_existing_handle_refused(self):
        (self.tmp / "submissions/t-fake-1").mkdir(parents=True)
        with self.assertRaises(SystemExit):
            byo_run.run(args(), lambda *a: GOOD)


class Cli(unittest.TestCase):
    def test_bad_handle_and_missing_cmd(self):
        for argv in (["--handle", "../x", "--label", "l", "--", "m"], ["--handle", "ok", "--label", "l"], ["--label", "l", "--", "m"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit), mock.patch("sys.stderr"):
                byo_run.main(argv)

    def test_print_prompt_needs_no_handle(self):
        with mock.patch("builtins.print") as out:
            self.assertEqual(byo_run.main(["--print-prompt"]), 0)
        self.assertIn("module dot8", out.call_args[0][0])


class OaiChat(unittest.TestCase):
    def test_posts_prompt_and_prints_reply(self):
        import io
        import json
        import oai_chat
        seen = {}

        def fake_urlopen(req, timeout):
            seen["url"], seen["body"], seen["auth"] = req.full_url, json.loads(req.data), req.get_header("Authorization")
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": "ANSWER"}}]}).encode())

        with mock.patch.object(oai_chat.urllib.request, "urlopen", fake_urlopen), \
                mock.patch("sys.stdin", io.StringIO("PROMPT")), mock.patch("sys.stdout", new_callable=io.StringIO) as out, \
                mock.patch.dict("os.environ", {"K": "secret"}):
            oai_chat.main(["--base-url", "http://x/v1/", "--model", "m", "--key-env", "K"])
        self.assertEqual(out.getvalue(), "ANSWER")
        self.assertEqual(seen["url"], "http://x/v1/chat/completions")
        self.assertEqual(seen["body"]["messages"][0]["content"], "PROMPT")
        self.assertEqual(seen["auth"], "Bearer secret")

    def test_retries_rate_limit_then_succeeds(self):
        import io
        import json
        import urllib.error
        import oai_chat
        calls, slept = [], []

        def fake_urlopen(req, timeout):
            calls.append(1)
            if len(calls) < 3:
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "7"}, None)
            return io.BytesIO(json.dumps({"choices": [{"message": {"content": "OK"}}]}).encode())

        req = oai_chat.urllib.request.Request("http://x/v1/chat/completions", data=b"{}")
        with mock.patch.object(oai_chat.urllib.request, "urlopen", fake_urlopen), mock.patch("sys.stderr"):
            reply = oai_chat.post(req, 5, 4, slept.append)
        self.assertEqual(reply["choices"][0]["message"]["content"], "OK")
        self.assertEqual(slept, [7, 7])

    def test_gives_up_and_does_not_retry_auth_errors(self):
        import urllib.error
        import oai_chat
        for code, expected_calls in ((401, 1), (408, 3), (429, 3)):
            calls = []

            def fake_urlopen(req, timeout):
                calls.append(1)
                raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)

            req = oai_chat.urllib.request.Request("http://x/v1/chat/completions", data=b"{}")
            with self.subTest(code=code), mock.patch.object(oai_chat.urllib.request, "urlopen", fake_urlopen), \
                    mock.patch("sys.stderr"), self.assertRaises(urllib.error.HTTPError):
                oai_chat.post(req, 5, 2, lambda s: None)
            self.assertEqual(len(calls), expected_calls)

    def test_stream_joins_content_deltas(self):
        import io
        import json
        import oai_chat
        seen = {}
        events = [": OPENROUTER PROCESSING", "",
                  'data: {"choices":[{"delta":{"role":"assistant","content":""}}]}', "",
                  'data: {"choices":[{"delta":{"reasoning_content":"think"}}]}', "",
                  'data: {"choices":[{"delta":{"content":"ANS"}}]}', "",
                  'data: {"choices":[{"delta":{"content":"WER"},"finish_reason":"stop"}]}', "",
                  "data: [DONE]", ""]

        def fake_urlopen(req, timeout):
            seen["body"] = json.loads(req.data)
            return io.BytesIO("\r\n".join(events).encode())

        with mock.patch.object(oai_chat.urllib.request, "urlopen", fake_urlopen), \
                mock.patch("sys.stdin", io.StringIO("PROMPT")), mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            oai_chat.main(["--base-url", "http://x/v1", "--model", "m", "--stream"])
        self.assertEqual(out.getvalue(), "ANSWER")
        self.assertIs(seen["body"]["stream"], True)

    def test_stream_cut_short_or_error_event_raises(self):
        import io
        import oai_chat
        for events in (['data: {"choices":[{"delta":{"content":"modu"}}]}'],
                       ['data: {"errors":[{"code":3007,"message":"AiError: Request timeout"}]}']):
            with self.subTest(events=events), self.assertRaises(RuntimeError):
                oai_chat.read_stream(io.BytesIO("\n".join(events).encode()))

    def test_reasoning_only_glm_response_reports_finish_reason(self):
        import io
        import json
        import oai_chat
        payload = io.BytesIO(
            b'data: {"choices":[{"delta":{"reasoning_content":"thinking"},"finish_reason":"length"}]}\n'
            b'data: [DONE]\n'
        )
        with mock.patch.object(oai_chat.urllib.request, "urlopen", return_value=payload) as request, \
                mock.patch("sys.stdin", io.StringIO("PROMPT")), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            rc = oai_chat.main(["--base-url", "http://x/v1", "--model", "@cf/zai-org/glm-4.7-flash",
                                "--stream", "--max-tokens", "8192", "--cloudflare-glm-no-thinking"])
        body = json.loads(request.call_args.args[0].data)
        self.assertEqual(body["max_completion_tokens"], 8192)
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertNotIn("max_tokens", body)
        self.assertEqual(rc, 1)
        self.assertIn("no answer content (finish_reason=length)", err.getvalue())
        self.assertIn("reasoning_content=8", err.getvalue())

    def test_stream_cut_reports_what_arrived(self):
        import io
        import oai_chat
        events = ['data: {"choices":[{"delta":{"role":"assistant","reasoning_content":"think"}}]}',
                  'data: {"choices":[{"delta":{"content":"modu"}}]}']
        clock = iter([10, 11, 309, 310]).__next__
        with self.assertRaises(oai_chat.StreamError) as cm:
            oai_chat.read_stream(io.BytesIO("\n".join(events).encode()), clock=clock)
        self.assertEqual(str(cm.exception), "stream ended without a finish_reason or [DONE] after 300s; "
                         "events: 2 (first at 1s, last at 299s); delta chars: content=4 reasoning_content=5")

    def test_stream_cut_or_broken_exits_1_with_one_line(self):
        import http.client
        import io
        import oai_chat
        event = b'data: {"choices":[{"delta":{"content":"modu"}}]}\n'

        class Broken(io.BytesIO):
            def __iter__(self):
                yield event
                raise http.client.IncompleteRead(b"")

        for body, how in ((io.BytesIO(event), r"ended without a finish_reason or \[DONE\]"),
                          (Broken(), r"broke \(IncompleteRead: .*\)")):
            with self.subTest(how=how), mock.patch.object(oai_chat.urllib.request, "urlopen", lambda req, timeout: body), \
                    mock.patch("sys.stdin", io.StringIO("PROMPT")), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                rc = oai_chat.main(["--base-url", "http://x/v1", "--model", "m", "--stream"])
            self.assertEqual(rc, 1)
            self.assertRegex(err.getvalue(),
                             r"^stream %s after \d+s; events: 1 \(first at \d+s, last at \d+s\); delta chars: content=4\n$" % how)

    def test_final_http_error_prints_body_without_traceback(self):
        import io
        import urllib.error
        import oai_chat

        def fake_urlopen(req, timeout):
            body = io.BytesIO(b'{"errors": [{"code": 3007,\n "message": "AiError: Request timeout"}]}')
            raise urllib.error.HTTPError(req.full_url, 408, "Request Timeout", {}, body)

        with mock.patch.object(oai_chat.urllib.request, "urlopen", fake_urlopen), \
                mock.patch("sys.stdin", io.StringIO("PROMPT")), mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            rc = oai_chat.main(["--base-url", "http://x/v1", "--model", "m", "--retries", "0"])
        self.assertEqual(rc, 1)
        self.assertRegex(err.getvalue(), r'^HTTP 408 after \d+s: \{"errors": \[\{"code": 3007, "message"[^\n]*\n$')


@unittest.skipUnless(shutil.which("yowasp-yosys"), "pinned yowasp-yosys from judge/requirements.txt is required")
class RealJudge(unittest.TestCase):
    def test_reference_answer_is_proved(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = byo_run.judge(byo_run.fast_judge.REF.read_text(), Path(tmp), "wasm", 60)
        self.assertEqual(result["status"], "proved")
        self.assertEqual(result["generic_cells"], byo_run.fast_judge.BASELINE)


class FreeSeedRecovery(unittest.TestCase):
    def test_cloudflare_thinking_disabled(self):
        import io
        import json
        import oai_chat
        for model in ("@cf/qwen/qwen3.8-27b", "@cf/google/gemma-4-26b-a4b-it"):
            reply = {"choices": [{"message": {"content": "answer"}}]}
            with mock.patch.object(oai_chat, "post", return_value=reply) as post, \
                    mock.patch("sys.stdin", io.StringIO("prompt")), mock.patch("sys.stdout"):
                self.assertEqual(oai_chat.main(["--base-url", "https://example.org", "--model", model,
                                                "--stream", "--cloudflare-no-thinking"]), 0)
            body = json.loads(post.call_args.args[0].data)
            self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
            self.assertTrue(body["stream"])

    def test_unavailable_free_route_only(self):
        import io
        import urllib.error
        import oai_chat
        for code, model, expected in [(404, "x:free", 75), (429, "x:free", 75),
                                      (401, "x:free", 1), (429, "x", 1)]:
            exc = urllib.error.HTTPError("https://example.org", code, "error", {}, None)
            with mock.patch.object(oai_chat, "post", side_effect=exc), mock.patch("sys.stdin", io.StringIO()):
                self.assertEqual(oai_chat.main(["--base-url", "https://example.org", "--model", model]), expected)
        with mock.patch.object(byo_run.subprocess, "run", return_value=mock.Mock(returncode=75, stderr="")):
            with self.assertRaises(byo_run.UnavailableModel):
                byo_run.call_model(["fake"], "prompt", 1)


if __name__ == "__main__":
    unittest.main()
