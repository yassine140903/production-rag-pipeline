"""Env-driven LLM role configuration (v2).

Each *role* (writer, decider, judge, ...) maps to a provider, a model, a base
URL and the NAME of the env var that holds the API key. Nothing here stores or
prints a key. Model names that come from env have no default: using a role whose
variable is unset raises ConfigError naming the variable.

All providers are OpenAI-compatible and are called through the `openai` SDK.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from typing import Any

from dotenv import load_dotenv

load_dotenv()

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
CLOUDFLARE_BASE_URL = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1"
CLOUDFLARE_ACCOUNT_ENV = "CLOUDFLARE_ACCOUNT_ID"  # part of the base URL, so masked like a key
CLOUDFLARE_TOKEN_ENV = "CLOUDFLARE_API_TOKEN"
LOCAL_BASE_URL_ENV = "LOCAL_LLM_BASE_URL"
LOCAL_DUMMY_KEY = "local"  # the SDK insists on a non-empty key; local servers ignore it

PROVIDERS = ("groq", "gemini", "cloudflare", "local")
# Local models accept only these efforts (D28a); Ollama maps none/high to think off/on.
LOCAL_EFFORTS = ("none", "high")


class ConfigError(RuntimeError):
    """A required setting is missing or invalid."""


def _require_env(name: str, why: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Environment variable {name} is not set ({why}).")
    return value


def validate_effort(provider: str, effort: str | None, role_name: str = "?") -> None:
    """Local roles accept only 'none' or 'high'; 'low' must never reach a local server."""
    if effort is not None and provider == "local" and effort not in LOCAL_EFFORTS:
        raise ConfigError(
            f"reasoning_effort={effort!r} is not supported for local role {role_name!r}: "
            f"local models accept only {', '.join(LOCAL_EFFORTS)} (D28a).")


@dataclass(frozen=True)
class RoleConfig:
    name: str
    provider: str
    model: str | None = None          # fixed model name, or None if read from env
    model_env: str | None = None      # env var holding the model name
    api_key_env: str | None = None    # NAME of the env var holding the key
    params: dict[str, Any] = field(default_factory=dict)  # temperature, reasoning_effort, ...
    num_ctx_env: str | None = None    # env var holding the server's configured context (local roles)

    def __post_init__(self) -> None:
        if self.provider not in PROVIDERS:
            raise ConfigError(f"Unknown provider {self.provider!r} for role {self.name!r}")
        validate_effort(self.provider, self.params.get("reasoning_effort"), self.name)

    # Resolved lazily so env changes and tests are respected.
    def resolved_model(self) -> str:
        if self.model:
            return self.model
        if not self.model_env:
            raise ConfigError(f"Role {self.name!r} has no model and no model_env")
        return _require_env(self.model_env, f"model for role '{self.name}'")

    def resolved_base_url(self) -> str:
        if self.provider == "groq":
            return GROQ_BASE_URL
        if self.provider == "gemini":
            return GEMINI_BASE_URL
        if self.provider == "cloudflare":
            account = _require_env(CLOUDFLARE_ACCOUNT_ENV, f"account of role '{self.name}'")
            return CLOUDFLARE_BASE_URL.format(account_id=account)
        return _require_env(LOCAL_BASE_URL_ENV, f"base URL of the local server for role '{self.name}'")

    def resolved_api_key(self) -> str:
        if self.provider == "local":
            return LOCAL_DUMMY_KEY
        assert self.api_key_env
        return _require_env(self.api_key_env, f"API key for role '{self.name}'")

    def resolved_num_ctx(self) -> int | None:
        """Configured context window in tokens, or None when the role has no setting (hosted
        roles, or the env var is unset) - the truncation guard is then skipped. The value
        must match what the server really runs with (e.g. PARAMETER num_ctx in the Modelfile)."""
        if not self.num_ctx_env:
            return None
        raw = os.environ.get(self.num_ctx_env, "").strip()
        if not raw:
            return None
        try:
            value = int(raw)
        except ValueError:
            value = 0
        if value <= 0:
            raise ConfigError(f"Environment variable {self.num_ctx_env} must be a positive integer, got {raw!r}.")
        return value

    def with_model(self, model: str) -> "RoleConfig":
        return replace(self, model=model)


ROLES: dict[str, RoleConfig] = {
    "writer": RoleConfig("writer", "groq", model="openai/gpt-oss-120b",
                         api_key_env="GROQ_API_KEY", params={"reasoning_effort": "low"}),
    # D58: the hosted decider runs on Cloudflare Workers AI. Cloudflare's default max_tokens is 256, which cuts
    # replies off; Groq's is large.
    "decider_hosted": RoleConfig("decider_hosted", "cloudflare", model="@cf/openai/gpt-oss-20b",
                                 api_key_env=CLOUDFLARE_TOKEN_ENV,
                                 params={"reasoning_effort": "low", "max_tokens": 4096}),  # D28, D58
    # The decider of passes 1 and 2 and of the first router runs, kept so their records can be read back.
    "decider_groq": RoleConfig("decider_groq", "groq", model="openai/gpt-oss-20b",
                               api_key_env="GROQ_API_KEY", params={"reasoning_effort": "low"}),
    "decider_local": RoleConfig("decider_local", "local", model_env="DECIDER_LOCAL_MODEL",
                                num_ctx_env="DECIDER_LOCAL_NUM_CTX",
                                params={"reasoning_effort": "none"}),  # frozen by "D28a update"
    "judge_groq": RoleConfig("judge_groq", "groq", model="qwen/qwen3.8-27b",
                             api_key_env="GROQ_API_KEY"),
    "judge_gemini": RoleConfig("judge_gemini", "gemini", model_env="JUDGE_GEMINI_MODEL",
                               api_key_env="GEMINI_API_KEY"),
    "judge_local": RoleConfig("judge_local", "local", model_env="JUDGE_LOCAL_MODEL",
                              num_ctx_env="JUDGE_LOCAL_NUM_CTX"),
}


# The frozen evaluation judge (D39, 21 Dec 2026): Groq qwen/qwen3.8-27b with prompts/judge_v2.md. Every comparison
# (M5, M7) scores with this role; do not change it, and do not switch judges mid-run (D28).
FROZEN_JUDGE_ROLE = "judge_groq"


def frozen_judge() -> RoleConfig:
    return get_role(FROZEN_JUDGE_ROLE)


def get_role(name: str) -> RoleConfig:
    try:
        return ROLES[name]
    except KeyError:
        raise ConfigError(f"Unknown LLM role {name!r}; known roles: {', '.join(ROLES)}") from None


def decider_local_models() -> list[str]:
    """Models listed in DECIDER_LOCAL_MODELS (comma-separated), in order, deduplicated."""
    raw = _require_env("DECIDER_LOCAL_MODELS", "comma-separated local decider candidates")
    models: list[str] = []
    for item in raw.split(","):
        item = item.strip()
        if item and item not in models:
            models.append(item)
    if not models:
        raise ConfigError("Environment variable DECIDER_LOCAL_MODELS is set but empty.")
    return models


# --- Agent, frozen by D59 (23 Dec 2026) ------------------------------------------------------------------------------
# Prompt v1 with pass 1's tool schema: 17/20 on the dev tuning rows on Cloudflare (v3: 9/20). No further prompt, schema
# or code tuning. The loop's default, so eval runs and POST /agent/query use it; numbers in eval_runs/m6/TUNING_AGENT.md.
AGENT_FORM_VERSION = "v1"


# --- Retrieval v2, frozen after D43 steps 5-8 on dev (21 Dec 2026; numbers in eval_runs/m4/TUNING.md) ---------------
# Kept: D40 context ranking, D42 splitting, document expansion (step 6), bge-small embeddings (step 7).
# Rejected on dev: synonyms (step 5), bge-reranker-base (step 8), and every M4b knob (pool, rerank off, weight, k).
RETRIEVAL_V2_RERANK_POOL = 20
RETRIEVAL_V2_RERANK = True
RETRIEVAL_V2_BM25_WEIGHT = 1.0
RETRIEVAL_V2_RRF_K = 60
RETRIEVAL_V2_SYNONYMS = False
RETRIEVAL_V2_EXPANSIONS = True
RETRIEVAL_V2_EMBEDDER = "BAAI/bge-small-en-v1.5"
RETRIEVAL_V2_EMBEDDER_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
RETRIEVAL_V2_COLLECTION = "gdpr_chunks_v2_bge"
RETRIEVAL_V2_INDEX = "gdpr_chunks_v2"
RETRIEVAL_V2_RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"
