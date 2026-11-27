from __future__ import annotations

from ai_wb.store.db import get_db, utc_now_iso


def log_llm_call(
    route: str,
    requested_model: str | None,
    response_model: str | None,
    prompt_tokens: int,
    completion_tokens: int,
    cost_usd: float,
) -> None:
    db = get_db()
    with db.session() as conn:
        conn.execute(
            """
            INSERT INTO llm_calls(route, requested_model, response_model, prompt_tokens, completion_tokens, cost_usd, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                route,
                requested_model,
                response_model,
                prompt_tokens,
                completion_tokens,
                cost_usd,
                utc_now_iso(),
            ),
        )


def estimate_cost(prompt: int, completion: int, model: str) -> float:
    if "free" in (model or "").lower():
        return 0.0
    return prompt * 2e-6 + completion * 6e-6
