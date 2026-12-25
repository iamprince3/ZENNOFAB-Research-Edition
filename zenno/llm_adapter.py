"""Optional provider-independent Local LLM adapter for ZENNO 7.0.

Strictly opt-in, disabled by default, localhost-only unless overridden carefully,
bounded timeouts, zero automatic model downloads, and never bypasses engineering verification.
"""

from __future__ import annotations

import json
from typing import Any, Optional
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener

from . import db

DEFAULT_LLM_SETTINGS = {
    "enabled": False,
    "provider": "disabled",
    "endpoint_url": "http://127.0.0.1:11434",
    "model_name": "qwen2.5:7b-instruct",
    "context_size": 4096,
    "timeout_s": 8.0,
    "max_tokens": 512,
    "connection_status": "Disabled (Deterministic Offline Engineering Mode Active)",
}


def _is_safe_local_endpoint(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https"):
            return False
        host = (parsed.hostname or "").lower()
        return host in ("127.0.0.1", "localhost", "::1")
    except Exception:
        return False


def get_llm_settings(user_id: str, db_path=None) -> dict[str, Any]:
    with db.connect(db_path) as conn:
        row = conn.execute("SELECT * FROM llm_settings WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return dict(DEFAULT_LLM_SETTINGS)
    enabled = bool(row["enabled"])
    provider = row["provider"]
    return {
        "enabled": enabled,
        "provider": provider,
        "endpoint_url": row["endpoint_url"],
        "model_name": row["model_name"],
        "context_size": int(row["context_size"]),
        "timeout_s": float(row["timeout_s"]),
        "max_tokens": int(row["max_tokens"]),
        "connection_status": (
            f"Configured ({provider}: {row['model_name']})"
            if enabled and provider != "disabled"
            else "Disabled (Deterministic Offline Engineering Mode Active)"
        ),
    }


def save_llm_settings(user_id: str, patch: dict[str, Any], db_path=None) -> dict[str, Any]:
    cur = get_llm_settings(user_id, db_path=db_path)
    endpoint = str(patch.get("endpoint_url", cur["endpoint_url"])).strip()
    if not _is_safe_local_endpoint(endpoint):
        raise ValueError("External remote LLM endpoints are disallowed by policy; use localhost / 127.0.0.1 local inference only.")
    enabled = bool(patch.get("enabled", cur["enabled"]))
    provider = str(patch.get("provider", cur["provider"])).strip().lower()
    if provider not in ("disabled", "ollama", "openai_local"):
        raise ValueError("Unsupported local provider. Choose 'disabled', 'ollama', or 'openai_local'.")
    if not enabled:
        provider = "disabled"
    model_name = str(patch.get("model_name", cur["model_name"])).strip()[:120]
    ctx = max(1024, min(32768, int(patch.get("context_size", cur["context_size"]))))
    timeout_s = max(1.0, min(20.0, float(patch.get("timeout_s", cur["timeout_s"]))))
    max_tok = max(64, min(2048, int(patch.get("max_tokens", cur["max_tokens"]))))
    now = db.utc_now_iso()
    with db.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO llm_settings (user_id, enabled, provider, endpoint_url, model_name, context_size, timeout_s, max_tokens, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                enabled = excluded.enabled,
                provider = excluded.provider,
                endpoint_url = excluded.endpoint_url,
                model_name = excluded.model_name,
                context_size = excluded.context_size,
                timeout_s = excluded.timeout_s,
                max_tokens = excluded.max_tokens,
                updated_at = excluded.updated_at
            """,
            (user_id, 1 if enabled else 0, provider, endpoint, model_name, ctx, timeout_s, max_tok, now),
        )
    return get_llm_settings(user_id, db_path=db_path)


def probe_local_llm(user_id: str, db_path=None) -> dict[str, Any]:
    """Check whether configured localhost inference daemon is reachable without side effects."""
    cfg = get_llm_settings(user_id, db_path=db_path)
    if not cfg["enabled"] or cfg["provider"] == "disabled":
        return {
            "available": False,
            "mode": "deterministic_offline",
            "reason": "Optional Local LLM is disabled. Full deterministic engineering intelligence active.",
            "settings": cfg,
        }
    if not _is_safe_local_endpoint(cfg["endpoint_url"]):
        return {"available": False, "mode": "deterministic_offline", "reason": "Non-local URL blocked.", "settings": cfg}
    opener = build_opener(ProxyHandler({}))
    probe_path = "/api/tags" if cfg["provider"] == "ollama" else "/v1/models"
    url = cfg["endpoint_url"].rstrip("/") + probe_path
    try:
        req = Request(url, method="GET")
        with opener.open(req, timeout=min(2.5, cfg["timeout_s"])) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return {
                "available": resp.status == 200,
                "mode": "local_llm_connected" if resp.status == 200 else "deterministic_offline",
                "provider": cfg["provider"],
                "models_preview": raw[:300],
                "settings": cfg,
            }
    except Exception as exc:
        return {
            "available": False,
            "mode": "deterministic_offline",
            "reason": f"Local LLM unavailable ({type(exc).__name__}); falling back cleanly to deterministic mode.",
            "settings": cfg,
        }


def optional_summarize_approved_context(user_id: str, context_summary: dict[str, Any], db_path=None) -> Optional[str]:
    """Optional structured helper: only runs if enabled AND reachable; never overrides solver truth."""
    probe = probe_local_llm(user_id, db_path=db_path)
    if not probe.get("available"):
        return None
    cfg = probe["settings"]
    opener = build_opener(ProxyHandler({}))
    prompt = (
        "Summarize these verified ZENNO computational outputs concisely without altering numbers or making unverified claims:\n"
        + json.dumps(context_summary, ensure_ascii=False)[:2000]
    )
    try:
        if cfg["provider"] == "ollama":
            body = json.dumps({
                "model": cfg["model_name"],
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"num_ctx": cfg["context_size"], "num_predict": cfg["max_tokens"]},
            }).encode("utf-8")
            url = cfg["endpoint_url"].rstrip("/") + "/api/chat"
        else:
            body = json.dumps({
                "model": cfg["model_name"],
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": cfg["max_tokens"],
            }).encode("utf-8")
            url = cfg["endpoint_url"].rstrip("/") + "/v1/chat/completions"
        req = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with opener.open(req, timeout=cfg["timeout_s"]) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if cfg["provider"] == "ollama":
            return str((data.get("message") or {}).get("content", "")).strip() or None
        choices = data.get("choices") or []
        if choices:
            return str((choices[0].get("message") or {}).get("content", "")).strip() or None
    except Exception:
        return None
    return None
