"""LLM backends for AVM.

Two backends, both stateless (each call sends a full prompt):

* ``claude-cli``  - shells out to Claude Code in headless mode (``claude -p``)
                    with every tool disabled, so it is used purely as a model.
                    Works with whatever login Claude Code already has.
* ``anthropic``   - the official Anthropic Python SDK (``pip install anthropic``).
                    Credentials: ``ant auth login`` or ANTHROPIC_API_KEY.

Pick one with ``--backend`` or AVM_BACKEND. ``auto`` prefers the SDK when it
is importable and credentials are configured, otherwise the Claude Code CLI.
"""

import json
import os
import shutil
import subprocess
import time

DEFAULT_MODEL = "claude-opus-5-6"


class LLMError(Exception):
    pass


class Completion(object):
    def __init__(self, text, model=None, cost_usd=None, seconds=None):
        self.text = text
        self.model = model
        self.cost_usd = cost_usd
        self.seconds = seconds


class ClaudeCLI(object):
    name = "claude-cli"

    def __init__(self, model=None, timeout=900):
        self.model = model  # None -> Claude Code's configured default
        self.timeout = timeout
        self.exe = shutil.which("claude")
        if not self.exe:
            raise LLMError("the `claude` CLI is not on PATH")

    def complete(self, system, prompt):
        cmd = [self.exe, "-p", "--tools", "", "--no-session-persistence",
               "--strict-mcp-config", "--output-format", "json",
               "--system-prompt", system]
        if self.model:
            cmd += ["--model", self.model]
        t0 = time.time()
        try:
            proc = subprocess.run(cmd, input=prompt.encode("utf-8"), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            raise LLMError("claude CLI timed out after %ss" % self.timeout)
        out = proc.stdout.decode("utf-8", "replace")
        try:
            data = json.loads(out)
        except ValueError:
            raise LLMError("claude CLI returned non-JSON output (exit %d): %s %s" % (
                proc.returncode, out[-500:], proc.stderr.decode("utf-8", "replace")[-500:]))
        if data.get("is_error"):
            raise LLMError("claude CLI error: %s" % str(data.get("result"))[:1000])
        models = list((data.get("modelUsage") or {}).keys())
        return Completion(data.get("result") or "", model=",".join(models) or self.model,
                          cost_usd=data.get("total_cost_usd"), seconds=time.time() - t0)


class AnthropicSDK(object):
    name = "anthropic"

    def __init__(self, model=None, effort="high"):
        try:
            import anthropic  # noqa: F401
        except ImportError:
            raise LLMError("the anthropic package is not installed (pip install anthropic)")
        import anthropic
        self.anthropic = anthropic
        self.client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or `ant auth login` profile
        self.model = model or DEFAULT_MODEL
        self.effort = effort

    def complete(self, system, prompt):
        t0 = time.time()
        # Streaming because outputs (full assembly listings) can be long.
        # fallbacks="default": if a safety classifier declines, the API reruns
        # the request on a fallback model inside the same call.
        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=64000,
            thinking={"type": "adaptive"},
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=system,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            raise LLMError("model declined the request")
        if msg.stop_reason == "max_tokens":
            raise LLMError("model output hit max_tokens")
        text = "".join(b.text for b in msg.content if b.type == "text")
        return Completion(text, model=msg.model, seconds=time.time() - t0)


def make_backend(name=None, model=None):
    name = name or os.environ.get("AVM_BACKEND", "auto")
    model = model or os.environ.get("AVM_MODEL") or None
    if name == "claude-cli":
        return ClaudeCLI(model)
    if name == "anthropic":
        return AnthropicSDK(model)
    if name == "auto":
        creds = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") \
            or os.environ.get("ANTHROPIC_PROFILE") \
            or os.path.isdir(os.path.expanduser("~/.config/anthropic"))
        if creds:
            try:
                return AnthropicSDK(model)
            except LLMError:
                pass
        return ClaudeCLI(model)
    raise LLMError("unknown backend %r (use claude-cli, anthropic or auto)" % name)
