from __future__ import annotations

import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from ai_wb.store.db import get_db, utc_now_iso

INVITE_TTL_DAYS = 7
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _normalize_code(raw: str) -> str:
    return raw.strip().upper().replace(" ", "")


def _generate_code() -> str:
    parts = []
    for _ in range(2):
        chunk = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
        parts.append(chunk)
    return f"AIWB-{'-'.join(parts)}"


def _hash_code(code: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def create_invite(label: str) -> dict[str, Any]:
    text = (label or "").strip()
    if not text:
        raise ValueError("label required")
    code = _generate_code()
    salt = secrets.token_hex(16)
    code_hash = _hash_code(_normalize_code(code), salt)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=INVITE_TTL_DAYS)
    created_at = utc_now_iso()
    expires_at = expires.isoformat()
    db = get_db()
    with db.session() as conn:
        cur = conn.execute(
            """
            INSERT INTO max_invite_codes(label, code_hash, salt, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (text, code_hash, salt, created_at, expires_at),
        )
        invite_id = int(cur.lastrowid)
    return {
        "id": invite_id,
        "label": text,
        "code": code,
        "expires_at": expires_at,
        "created_at": created_at,
    }


def list_invites() -> list[dict[str, Any]]:
    db = get_db()
    with db.session() as conn:
        rows = conn.execute(
            """
            SELECT id, label, created_at, expires_at, used_at,
                   used_by_max_user_id, used_chat_id
            FROM max_invite_codes
            ORDER BY id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def delete_invite(invite_id: int) -> bool:
    db = get_db()
    with db.session() as conn:
        row = conn.execute(
            "SELECT id, used_at FROM max_invite_codes WHERE id = ?", (invite_id,)
        ).fetchone()
        if not row or row["used_at"]:
            return False
        conn.execute("DELETE FROM max_invite_codes WHERE id = ?", (invite_id,))
    return True


def redeem_code(
    conn: sqlite3.Connection,
    raw_code: str,
    max_user_id: int,
    chat_id: int,
) -> tuple[bool, str]:
    code = _normalize_code(raw_code)
    if not code or len(code) < 8:
        return False, "Отправьте код вида AIWB-XXXX-XXXX из настроек AI-WB."
    now = datetime.now(timezone.utc)
    rows = conn.execute(
        """
        SELECT id, label, code_hash, salt, expires_at, used_at
        FROM max_invite_codes
        WHERE used_at IS NULL
        ORDER BY id DESC
        """
    ).fetchall()
    match = None
    for row in rows:
        if _hash_code(code, row["salt"]) == row["code_hash"]:
            match = row
            break
    if not match:
        return False, "Код не найден или уже использован."
    try:
        exp = datetime.fromisoformat(str(match["expires_at"]).replace("Z", "+00:00"))
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
    except ValueError:
        return False, "Код недействителен."
    if now > exp:
        return False, "Срок действия кода истёк. Запросите новый в настройках."
    linked_at = utc_now_iso()
    conn.execute(
        """
        UPDATE max_invite_codes
        SET used_at = ?, used_by_max_user_id = ?, used_chat_id = ?
        WHERE id = ?
        """,
        (linked_at, max_user_id, chat_id, match["id"]),
    )
    conn.execute(
        """
        UPDATE max_subscribers SET revoked_at = ?
        WHERE max_user_id = ? AND revoked_at IS NULL
        """,
        (linked_at, max_user_id),
    )
    conn.execute(
        """
        INSERT INTO max_subscribers(max_user_id, chat_id, label, linked_at, revoked_at)
        VALUES (?, ?, ?, ?, NULL)
        """,
        (max_user_id, chat_id, match["label"], linked_at),
    )
    return True, (
        f"Подписка активна ({match['label']}). "
        "Вы будете получать уведомления об аномалиях и инцидентах после разбора агентом."
    )
