#!/usr/bin/env python3
"""Minimal stdin -> OpenAI-compatible chat completion -> stdout adapter for byo_run.py.

Works with local servers (llama.cpp llama-server, ollama /v1, vLLM) and hosted
OpenAI-compatible APIs. The optional API key is read from the environment
variable named by --key-env and is only sent to --base-url. --stream reads the
reply as server-sent events, for hosts that time out long non-streamed replies.

  python tools/byo_run.py --handle me-local-1 --label "model via llama.cpp" -- \
      python tools/oai_chat.py --base-url http://127.0.0.1:8080/v1 --model my-model
  OPENROUTER_API_KEY=... python tools/byo_run.py --handle me-or-1 --label "<model>:free via OpenRouter" -- \
      python tools/oai_chat.py --base-url https://openrouter.ai/api/v1 --model <model>:free --key-env OPENROUTER_API_KEY
"""
import argparse
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request

RETRY_CODES = {408, 429, 500, 502, 503, 504}


def error_body(e):
    """Start of an HTTP error response on one line (Workers AI puts its error code there)."""
    try:
        return " ".join(e.read(200).decode("utf-8", "replace").split())
    except Exception:  # best effort: only used for the log line
        return ""


class StreamError(RuntimeError):
    """The event stream carried an error event, broke, or stopped before the reply finished."""


def read_stream(r, start=None, clock=time.monotonic):
    """Join the content deltas of a server-sent event stream ("stream": true).

    If the stream stops before a finish_reason or [DONE], or the connection
    breaks, StreamError says what had arrived: seconds since the request, the
    number of events and when the first and last came, and characters per
    delta field (content, reasoning_content, ...)."""
    start = clock() if start is None else start
    parts, chars, events, first, last = [], {}, 0, 0, 0
    finish_reason = None

    def stopped(how):
        got = "events: %d" % events
        if events:
            got += " (first at %ds, last at %ds); delta chars: %s" % (
                first, last, " ".join("%s=%d" % kv for kv in sorted(chars.items())) or "none")
        return StreamError("stream %s after %ds; %s" % (how, clock() - start, got))

    try:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue  # blank separators and ": keep-alive" comments
            data = line[5:].strip()
            if data == "[DONE]":
                finish_reason = finish_reason or "[DONE]"
                break
            last = clock() - start
            first = first if events else last
            events += 1
            chunk = json.loads(data)
            if chunk.get("error") or chunk.get("errors"):
                raise StreamError("error event in stream: %s" % data[:200])
            for c in chunk.get("choices") or []:
                delta = c.get("delta") or {}
                for k, v in delta.items():
                    if k != "role" and isinstance(v, str):
                        chars[k] = chars.get(k, 0) + len(v)
                parts.append(delta.get("content") or "")
                finish_reason = c.get("finish_reason") or finish_reason
    except (OSError, http.client.HTTPException) as e:
        raise stopped("broke (%s: %s)" % (type(e).__name__, e)) from e
    if finish_reason is None:
        raise stopped("ended without a finish_reason or [DONE]")
    content = "".join(parts)
    if not content.strip():
        raise stopped("finished with no answer content (finish_reason=%s)" % finish_reason)
    return {"choices": [{"message": {"content": content}}]}


def post(req, timeout, retries, sleep=time.sleep, stream=False):
    """POST with backoff on rate limits and transient server errors (free tiers return 429 often)."""
    for i in range(retries + 1):
        start = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return read_stream(r, start) if stream else json.load(r)
        except urllib.error.HTTPError as e:
            body = error_body(e)
            note = "HTTP %d after %ds%s" % (e.code, time.monotonic() - start, ": " + body if body else "")
            if e.code not in RETRY_CODES or i == retries:
                print(note, file=sys.stderr)
                raise
            wait = e.headers.get("Retry-After") if e.headers else None
            delay = min(int(wait), 120) if wait and wait.isdigit() else 15 * 2 ** i
            print("%s; retry %d/%d in %ds" % (note, i + 1, retries, delay), file=sys.stderr)
            sleep(delay)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--key-env", help="environment variable holding the API key (optional)")
    p.add_argument("--max-tokens", type=int, default=16384)
    p.add_argument("--cloudflare-glm-no-thinking", action="store_true",
                   help="use Cloudflare GLM 4.7 Flash's completion budget and disable thinking")
    p.add_argument("--cloudflare-no-thinking", action="store_true",
                   help="disable reasoning for Workers AI Qwen and Gemma")
    p.add_argument("--temperature", type=float, default=0.6)
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--retries", type=int, default=4, help="retries on HTTP 408/429/5xx with backoff")
    p.add_argument("--stream", action="store_true", help="request and read the reply as server-sent events")
    a = p.parse_args(argv)
    if a.cloudflare_glm_no_thinking and a.model != "@cf/zai-org/glm-4.7-flash":
        p.error("--cloudflare-glm-no-thinking requires @cf/zai-org/glm-4.7-flash")
    if a.cloudflare_no_thinking and a.model not in {
            "@cf/qwen/qwen3.8-27b", "@cf/google/gemma-4-26b-a4b-it"}:
        p.error("--cloudflare-no-thinking requires a supported Workers AI Qwen or Gemma model")
    headers = {"Content-Type": "application/json"}
    if a.key_env:
        key = os.environ.get(a.key_env)
        if not key:
            p.error("environment variable %s is not set" % a.key_env)
        headers["Authorization"] = "Bearer " + key
    body = {"model": a.model, "messages": [{"role": "user", "content": sys.stdin.read()}],
            "temperature": a.temperature}
    if a.cloudflare_glm_no_thinking:
        body["max_completion_tokens"] = a.max_tokens
        body["chat_template_kwargs"] = {"enable_thinking": False}
    else:
        body["max_tokens"] = a.max_tokens
    if a.cloudflare_no_thinking:
        body["chat_template_kwargs"] = {"enable_thinking": False}
    if a.stream:
        body["stream"] = True
    req = urllib.request.Request(a.base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode(), headers=headers)
    try:
        reply = post(req, a.timeout, a.retries, stream=a.stream)
    except urllib.error.HTTPError as e:
        # Signal unavailable free routes separately from auth and harness errors.
        if e.code in (404, 429) and a.model.endswith(":free"):
            return 75
        # post() printed the code, time and error body; byo_run keeps only the
        # last 300 characters of stderr, which a traceback would fill.
        return 1
    except StreamError as e:
        print(e, file=sys.stderr)  # one line, for the same reason
        return 1
    sys.stdout.write(reply["choices"][0]["message"]["content"] or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
