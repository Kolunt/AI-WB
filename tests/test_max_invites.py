from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ai_wb.max.invites import create_invite, delete_invite, list_invites, redeem_code
from ai_wb.store.db import Database, utc_now_iso


def test_invite_redeem_single_use(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    created = create_invite("test user")
    code = created["code"]
    with db.session() as conn:
        ok, msg = redeem_code(conn, code, 1001, 2002)
        assert ok is True
        ok2, _ = redeem_code(conn, code, 1002, 2003)
        assert ok2 is False
    with db.session() as conn:
        row = conn.execute(
            "SELECT label FROM max_subscribers WHERE max_user_id = 1001 AND revoked_at IS NULL"
        ).fetchone()
        assert row["label"] == "test user"


def test_invite_expired(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    created = create_invite("late")
    code = created["code"]
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    with db.session() as conn:
        conn.execute(
            "UPDATE max_invite_codes SET expires_at = ? WHERE id = ?",
            (past, created["id"]),
        )
        ok, msg = redeem_code(conn, code, 1, 2)
        assert ok is False
        assert "истёк" in msg.lower() or "истек" in msg.lower()


def test_delete_unused_invite(tmp_path):
    db_path = tmp_path / "t.sqlite"
    db = Database(db_path)
    db.migrate()
    import ai_wb.store.db as db_mod

    db_mod._db = db
    created = create_invite("x")
    assert delete_invite(created["id"]) is True
    assert list_invites() == []
