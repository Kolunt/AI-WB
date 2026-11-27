from __future__ import annotations

import csv
from pathlib import Path

from ai_wb.settings import get_settings
from ai_wb.store.db import get_db, utc_now_iso


def import_sku_csv(path: Path | None = None) -> int:
    path = path or get_settings().sku_csv_path
    if not path.exists():
        return 0
    db = get_db()
    count = 0
    with db.session() as conn:
        with path.open(encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                nm = row.get("nm_id") or row.get("nmId") or row.get("nm")
                cost = row.get("cost_rub") or row.get("cost")
                if not nm or not cost:
                    continue
                priority = int(row.get("priority") or 0)
                conn.execute(
                    """
                    INSERT INTO sku(nm_id, cost_rub, priority) VALUES (?, ?, ?)
                    ON CONFLICT(nm_id) DO UPDATE SET cost_rub=excluded.cost_rub, priority=excluded.priority
                    """,
                    (int(nm), float(cost), priority),
                )
                count += 1
        db.set_meta(conn, "sku_imported_at", utc_now_iso())
    return count
