"""Provider abstraction. Default: Azure AI Foundry (Agent Service).
Fallback: any OpenAI-compatible endpoint, with a local Python sandbox
instead of Code Interpreter. All credentials come from environment vars.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field

CHEAP = os.getenv("ELR_MODEL_CHEAP", "gpt-5-mini")
STRONG = os.getenv("ELR_MODEL_STRONG", "gpt-5")
CODE = os.getenv("ELR_MODEL_CODE", CHEAP)   # model for the Code Interpreter agent (heaviest token user)
EFFORT = os.getenv("ELR_REASONING_EFFORT", "low")  # minimal|low|medium|high (gpt-5 family)


def _extra(model):
    return {"reasoning": {"effort": EFFORT}} if model.startswith(("gpt-5", "o")) and EFFORT else {}


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    by_model: dict = field(default_factory=dict)

    def add(self, model: str, resp, dt: float):
        u = getattr(resp, "usage", None)
        i = getattr(u, "input_tokens", 0) or 0
        o = getattr(u, "output_tokens", 0) or 0
        self.calls += 1
        self.input_tokens += i
        self.output_tokens += o
        self.seconds += dt
        m = self.by_model.setdefault(model, {"calls": 0, "in": 0, "out": 0})
        m["calls"] += 1; m["in"] += i; m["out"] += o


USAGE = Usage()


def with_retry(fn, tries: int = int(os.getenv("ELR_MAX_RETRIES", 6))):
    """Retry on rate limits (429) and transient 5xx with exponential backoff."""
    for k in range(tries):
        try:
            return fn()
        except Exception as e:
            code = getattr(e, "status_code", None) or getattr(getattr(e, "response", None), "status_code", None)
            transient = code in (408, 409, 429, 500, 502, 503, 504) or "rate limit" in str(e).lower()
            if not transient or k == tries - 1:
                raise
            ra = getattr(getattr(e, "response", None), "headers", {}) or {}
            wait = float(ra.get("retry-after", 0) or 0) or min(60, 2 ** k * 3)
            time.sleep(wait)


def parse_json(text: str):
    """Extract the first JSON object/array from a model reply."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise ValueError(f"no JSON in reply: {text[:200]}")
    return json.loads(text[start:text.rfind("}" if text[start] == "{" else "]") + 1])


class Backend:
    name = "base"

    def ask(self, model: str, instructions: str, prompt: str) -> str: ...
    def run_code_agent(self, instructions: str, prompt: str, files: list[str]) -> str: ...


class AzureFoundryBackend(Backend):
    """Uses Foundry prompt agents; the compute agent gets Code Interpreter."""
    name = "azure-foundry"

    def __init__(self):
        from azure.ai.projects import AIProjectClient
        from azure.identity import DefaultAzureCredential
        self.project = AIProjectClient(endpoint=os.environ["AZURE_AI_PROJECT_ENDPOINT"],
                                       credential=DefaultAzureCredential())
        self.openai = self.project.get_openai_client()

    def ask(self, model, instructions, prompt):
        t = time.time()
        r = with_retry(lambda: self.openai.responses.create(model=model, instructions=instructions, input=prompt, **_extra(model)))
        USAGE.add(model, r, time.time() - t)
        return r.output_text

    def run_code_agent(self, instructions, prompt, files):
        from azure.ai.projects.models import (AutoCodeInterpreterToolParam, CodeInterpreterTool,
                                              PromptAgentDefinition)
        ids = []
        for f in files:
            with open(f, "rb") as fh:
                ids.append(self.openai.files.create(purpose="assistants", file=fh).id)
        agent = self.project.agents.create_version(
            agent_name=f"elr-compute-{uuid.uuid4().hex[:8]}",   # unique: claims run in parallel
            definition=PromptAgentDefinition(
                model=CODE, instructions=instructions,
                tools=[CodeInterpreterTool(container=AutoCodeInterpreterToolParam(file_ids=ids))]),
            description="Evidence-Locked Reviewer: re-runs paper analyses on supplied data.")
        try:
            conv = self.openai.conversations.create()
            t = time.time()
            r = with_retry(lambda: self.openai.responses.create(
                conversation=conv.id, input=prompt,
                extra_body={"agent_reference": {"name": agent.name, "type": "agent_reference"}}))
            USAGE.add(CODE + "+code", r, time.time() - t)
            return r.output_text
        finally:
            self.project.agents.delete_version(agent_name=agent.name, agent_version=agent.version)
            for i in ids:
                try:
                    self.openai.files.delete(i)
                except Exception:
                    pass


class OpenAICompatBackend(Backend):
    """Fallback for judges without Azure. Code runs in a local subprocess."""
    name = "openai-compatible"

    def __init__(self):
        from openai import OpenAI
        self.client = OpenAI()  # OPENAI_API_KEY / OPENAI_BASE_URL from env

    def ask(self, model, instructions, prompt):
        t = time.time()
        r = with_retry(lambda: self.client.responses.create(model=model, instructions=instructions, input=prompt, **_extra(model)))
        USAGE.add(model, r, time.time() - t)
        return r.output_text

    def run_code_agent(self, instructions, prompt, files):
        from .sandbox import run_python
        code = self.ask(CODE, instructions + "\nReturn ONLY one python code block. Files are in the "
                        "current directory. Print a final JSON line with your results.", prompt)
        m = re.search(r"```(?:python)?\s*(.*?)```", code, re.S)
        out = run_python(m.group(1) if m else code, files)
        return f"CODE:\n{code}\n\nOUTPUT:\n{out}"


def get_backend() -> Backend:
    b = os.getenv("ELR_BACKEND", "azure").lower()
    return OpenAICompatBackend() if b == "openai" else AzureFoundryBackend()
