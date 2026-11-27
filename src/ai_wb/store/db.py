from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator, Iterator

from ai_wb.settings import get_settings

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
INSERT OR IGNORE INTO schema_version (version) VALUES (1);

CREATE TABLE IF NOT EXISTS campaigns (
    advert_id INTEGER PRIMARY KEY,
    name TEXT,
    status INTEGER,
    bid_type TEXT,
    payment_type TEXT,
    nms_json TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS budget_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    advert_id INTEGER NOT NULL,
    balance_rub REAL NOT NULL,
    captured_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_budget_snapshots_advert ON budget_snapshots(advert_id, captured_at);

CREATE TABLE IF NOT EXISTS stat_days (
    day TEXT NOT NULL,
    advert_id INTEGER NOT NULL,
    nm_id INTEGER,
    views INTEGER DEFAULT 0,
    clicks INTEGER DEFAULT 0,
    spend_rub REAL DEFAULT 0,
    orders INTEGER DEFAULT 0,
    order_sum_rub REAL DEFAULT 0,
    PRIMARY KEY (day, advert_id, nm_id)
);

CREATE TABLE IF NOT EXISTS cluster_stats (
    day TEXT NOT NULL,
    advert_id INTEGER NOT NULL,
    cluster TEXT NOT NULL,
    spend_rub REAL DEFAULT 0,
    clicks INTEGER DEFAULT 0,
    orders INTEGER DEFAULT 0,
    PRIMARY KEY (day, advert_id, cluster)
);

CREATE TABLE IF NOT EXISTS sku (
    nm_id INTEGER PRIMARY KEY,
    cost_rub REAL NOT NULL,
    priority INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS stock_snapshots (
    nm_id INTEGER NOT NULL,
    qty INTEGER NOT NULL,
    captured_at TEXT NOT NULL,
    PRIMARY KEY (nm_id, captured_at)
);

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule TEXT NOT NULL,
    advert_id INTEGER,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    metric TEXT NOT NULL,
    advert_id INTEGER,
    baseline REAL,
    current REAL,
    payload_json TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS explanations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER,
    anomaly_id INTEGER,
    text TEXT NOT NULL,
    action TEXT NOT NULL,
    payload_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS campaign_drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    body_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed',
    wb_advert_id INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    ref_id INTEGER,
    request_json TEXT,
    response_code INTEGER,
    response_body TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route TEXT NOT NULL,
    requested_model TEXT,
    response_model TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cost_usd REAL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS email_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    ref_key TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    UNIQUE(kind, ref_key)
);

CREATE TABLE IF NOT EXISTS job_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS crew_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    crew_name TEXT NOT NULL,
    inputs_json TEXT,
    output_json TEXT,
    ok INTEGER NOT NULL DEFAULT 0,
    duration_ms INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_index_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    source_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    last_error TEXT,
    updated_at TEXT NOT NULL,
    UNIQUE(source_type, source_id)
);

CREATE TABLE IF NOT EXISTS config_overrides (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

MIGRATION_V2_SQL = """
UPDATE schema_version SET version = 2 WHERE version = 1;
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def migrate(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
            version = int(row["version"]) if row else 1
            if version < 2:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS crew_runs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        event TEXT NOT NULL,
                        crew_name TEXT NOT NULL,
                        inputs_json TEXT,
                        output_json TEXT,
                        ok INTEGER NOT NULL DEFAULT 0,
                        duration_ms INTEGER,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS memory_index_queue (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_type TEXT NOT NULL,
                        source_id INTEGER NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending',
                        last_error TEXT,
                        updated_at TEXT NOT NULL,
                        UNIQUE(source_type, source_id)
                    );
                    """
                )
                conn.execute("UPDATE schema_version SET version = 2")
                version = 2
            if version < 3:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS config_overrides (
                        key TEXT PRIMARY KEY,
                        value_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    """
                )
                conn.execute("UPDATE schema_version SET version = 3")
                version = 3
            if version < 4:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS spend_intraday_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        advert_id INTEGER NOT NULL,
                        day TEXT NOT NULL,
                        spend_cumulative_rub REAL NOT NULL,
                        orders INTEGER DEFAULT 0,
                        order_sum_rub REAL DEFAULT 0,
                        clicks INTEGER DEFAULT 0,
                        captured_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_spend_intraday_advert
                        ON spend_intraday_snapshots(advert_id, captured_at);

                    CREATE TABLE IF NOT EXISTS daily_limit_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        advert_id INTEGER NOT NULL,
                        daily_limit_rub REAL,
                        captured_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_daily_limit_advert
                        ON daily_limit_snapshots(advert_id, captured_at);
                    """
                )
                cols = {
                    r[1]
                    for r in conn.execute("PRAGMA table_info(budget_snapshots)").fetchall()
                }
                if "campaign_status" not in cols:
                    conn.execute(
                        "ALTER TABLE budget_snapshots ADD COLUMN campaign_status INTEGER"
                    )
                conn.execute("UPDATE schema_version SET version = 4")
                version = 4
            if version < 5:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS case_reviews (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        anomaly_id INTEGER NOT NULL UNIQUE,
                        verdict TEXT NOT NULL,
                        user_comment TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )
                acols = {r[1] for r in conn.execute("PRAGMA table_info(anomalies)").fetchall()}
                if "rule" not in acols:
                    conn.execute(
                        "ALTER TABLE anomalies ADD COLUMN rule TEXT NOT NULL DEFAULT 'period'"
                    )
                if "incident_id" not in acols:
                    conn.execute("ALTER TABLE anomalies ADD COLUMN incident_id INTEGER")
                if "updated_at" not in acols:
                    conn.execute("ALTER TABLE anomalies ADD COLUMN updated_at TEXT")
                conn.execute(
                    """
                    UPDATE anomalies SET rule = COALESCE(NULLIF(metric, ''), 'period')
                    WHERE rule IS NULL OR rule = 'period'
                    """
                )
                conn.execute(
                    "UPDATE anomalies SET updated_at = created_at WHERE updated_at IS NULL"
                )
                conn.execute("UPDATE schema_version SET version = 5")
                version = 5
            if version < 6:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS case_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        case_type TEXT NOT NULL,
                        case_id INTEGER NOT NULL,
                        role TEXT NOT NULL,
                        body TEXT NOT NULL,
                        meta_json TEXT,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_case_messages_case
                        ON case_messages(case_type, case_id, created_at);
                    """
                )
                conn.execute("UPDATE schema_version SET version = 6")
                version = 6
            if version < 7:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS max_invite_codes (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        label TEXT NOT NULL,
                        code_hash TEXT NOT NULL,
                        salt TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        used_at TEXT,
                        used_by_max_user_id INTEGER,
                        used_chat_id INTEGER
                    );
                    CREATE INDEX IF NOT EXISTS idx_max_invite_expires
                        ON max_invite_codes(expires_at);

                    CREATE TABLE IF NOT EXISTS max_subscribers (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        max_user_id INTEGER NOT NULL,
                        chat_id INTEGER NOT NULL,
                        label TEXT NOT NULL,
                        linked_at TEXT NOT NULL,
                        revoked_at TEXT
                    );
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_max_subscribers_user
                        ON max_subscribers(max_user_id) WHERE revoked_at IS NULL;
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_max_subscribers_chat
                        ON max_subscribers(chat_id) WHERE revoked_at IS NULL;

                    CREATE TABLE IF NOT EXISTS max_notify_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        kind TEXT NOT NULL,
                        ref_key TEXT NOT NULL,
                        sent_at TEXT NOT NULL,
                        UNIQUE(kind, ref_key)
                    );
                    """
                )
                conn.execute("UPDATE schema_version SET version = 7")
                version = 7
            if version >= 5:
                _backfill_legacy_incidents_to_anomalies(conn)
            conn.commit()

    @contextmanager
    def session(self) -> Generator[sqlite3.Connection, None, None]:
        conn = self.connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def set_meta(self, conn: sqlite3.Connection, key: str, value: str) -> None:
        conn.execute(
            "INSERT INTO job_meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )

    def get_meta(self, conn: sqlite3.Connection, key: str) -> str | None:
        row = conn.execute("SELECT value FROM job_meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def json_dumps(self, obj: Any) -> str:
        return json.dumps(obj, ensure_ascii=False)


def _backfill_legacy_incidents_to_anomalies(conn: sqlite3.Connection) -> None:
    """Import open/explained incidents (pre–anomaly flow) into anomalies queue."""
    import json

    rows = conn.execute(
        """
        SELECT i.id, i.rule, i.advert_id, i.payload_json, i.status, i.created_at, i.updated_at
        FROM incidents i
        WHERE i.status IN ('open', 'explained')
          AND NOT EXISTS (
            SELECT 1 FROM anomalies a
            WHERE a.incident_id = i.id
               OR (a.payload_json LIKE '%"legacy_incident_id": ' || i.id || '%')
          )
        """
    ).fetchall()
    for inc in rows:
        try:
            payload = json.loads(inc["payload_json"] or "{}")
        except json.JSONDecodeError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        payload["legacy_incident_id"] = inc["id"]
        ex = conn.execute(
            "SELECT 1 FROM explanations WHERE incident_id = ? LIMIT 1",
            (inc["id"],),
        ).fetchone()
        anom_status = "explained" if ex else "open"
        rule = inc["rule"] or "burn"
        conn.execute(
            """
            INSERT INTO anomalies(
                period, metric, rule, advert_id, baseline, current,
                payload_json, status, created_at, updated_at
            )
            VALUES ('legacy', ?, ?, ?, 0, 0, ?, ?, ?, ?)
            """,
            (
                rule,
                rule,
                inc["advert_id"],
                json.dumps(payload, ensure_ascii=False),
                anom_status,
                inc["created_at"],
                inc["updated_at"],
            ),
        )


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        _db = Database(get_settings().database_path)
        _db.migrate()
    return _db
