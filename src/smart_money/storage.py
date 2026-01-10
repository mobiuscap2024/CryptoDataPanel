from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
from dataclasses import dataclass
from typing import Iterable, Optional

from .models import Operation


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS watch_addresses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chain TEXT NOT NULL,
  address TEXT NOT NULL,
  label TEXT,
  tags TEXT,
  added_at TEXT NOT NULL,
  last_synced_at TEXT,
  enabled INTEGER NOT NULL DEFAULT 1,
  notify_enabled INTEGER NOT NULL DEFAULT 0,
  UNIQUE(chain, address)
);

CREATE TABLE IF NOT EXISTS operations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  address_id INTEGER NOT NULL,
  op_key TEXT NOT NULL,
  chain TEXT NOT NULL,
  ts TEXT NOT NULL,
  op_type TEXT NOT NULL,
  asset TEXT,
  amount REAL,
  direction TEXT,
  tx_id TEXT,
  link TEXT,
  meta_json TEXT NOT NULL,
  FOREIGN KEY(address_id) REFERENCES watch_addresses(id),
  UNIQUE(address_id, op_key)
);

CREATE INDEX IF NOT EXISTS idx_ops_ts ON operations(ts);
CREATE INDEX IF NOT EXISTS idx_ops_addr_ts ON operations(address_id, ts);
"""


@dataclass(frozen=True)
class SmartMoneyStore:
    db_path: str

    def _connect(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            # Lightweight migrations for older DBs
            cols = [r["name"] for r in conn.execute("PRAGMA table_info(watch_addresses)").fetchall()]
            if "notify_enabled" not in cols:
                conn.execute("ALTER TABLE watch_addresses ADD COLUMN notify_enabled INTEGER NOT NULL DEFAULT 0")

    def upsert_address(
        self,
        *,
        chain: str,
        address: str,
        label: str | None = None,
        tags: str | None = None,
        enabled: bool = True,
        notify_enabled: bool = False,
    ) -> int:
        self.init()
        now = dt.datetime.utcnow().isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO watch_addresses(chain, address, label, tags, added_at, enabled, notify_enabled)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chain, address) DO UPDATE SET
                  label=excluded.label,
                  tags=excluded.tags,
                  enabled=excluded.enabled,
                  notify_enabled=excluded.notify_enabled
                """,
                (chain, address, label, tags, now, 1 if enabled else 0, 1 if notify_enabled else 0),
            )
            row = conn.execute(
                "SELECT id FROM watch_addresses WHERE chain=? AND address=?",
                (chain, address),
            ).fetchone()
            assert row is not None
            return int(row["id"])

    def list_addresses(self) -> list[dict[str, object]]:
        self.init()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, chain, address, label, tags, added_at, last_synced_at, enabled, notify_enabled FROM watch_addresses ORDER BY added_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def update_address_fields(
        self,
        address_id: int,
        *,
        label: str | None,
        tags: str | None,
        enabled: bool,
        notify_enabled: bool,
    ) -> None:
        self.init()
        with self._connect() as conn:
            conn.execute(
                "UPDATE watch_addresses SET label=?, tags=?, enabled=?, notify_enabled=? WHERE id=?",
                (label, tags, 1 if enabled else 0, 1 if notify_enabled else 0, address_id),
            )

    def delete_address(self, address_id: int) -> None:
        self.init()
        with self._connect() as conn:
            conn.execute("DELETE FROM operations WHERE address_id=?", (address_id,))
            conn.execute("DELETE FROM watch_addresses WHERE id=?", (address_id,))

    def set_last_synced(self, address_id: int, ts: dt.datetime) -> None:
        self.init()
        with self._connect() as conn:
            conn.execute(
                "UPDATE watch_addresses SET last_synced_at=? WHERE id=?",
                (ts.isoformat(), address_id),
            )

    def get_last_synced(self, address_id: int) -> Optional[dt.datetime]:
        self.init()
        with self._connect() as conn:
            row = conn.execute("SELECT last_synced_at FROM watch_addresses WHERE id=?", (address_id,)).fetchone()
        if not row or not row["last_synced_at"]:
            return None
        try:
            return dt.datetime.fromisoformat(row["last_synced_at"])
        except Exception:
            return None

    def insert_operations(self, address_id: int, ops: Iterable[Operation]) -> int:
        self.init()
        inserted = 0
        with self._connect() as conn:
            for op in ops:
                try:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO operations(
                          address_id, op_key, chain, ts, op_type, asset, amount, direction, tx_id, link, meta_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            address_id,
                            op.op_key,
                            op.chain,
                            op.ts.isoformat(),
                            op.op_type,
                            op.asset,
                            op.amount,
                            op.direction,
                            op.tx_id,
                            op.link,
                            op.meta_json,
                        ),
                    )
                    if conn.total_changes > 0:
                        inserted += 1
                except Exception:
                    continue
        return inserted

    def insert_operations_returning(self, address_id: int, ops: Iterable[Operation]) -> list[Operation]:
        """
        Insert operations and return the subset that were newly inserted (deduped by UNIQUE constraint).
        """
        self.init()
        inserted_ops: list[Operation] = []
        with self._connect() as conn:
            for op in ops:
                try:
                    cur = conn.execute(
                        """
                        INSERT OR IGNORE INTO operations(
                          address_id, op_key, chain, ts, op_type, asset, amount, direction, tx_id, link, meta_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            address_id,
                            op.op_key,
                            op.chain,
                            op.ts.isoformat(),
                            op.op_type,
                            op.asset,
                            op.amount,
                            op.direction,
                            op.tx_id,
                            op.link,
                            op.meta_json,
                        ),
                    )
                    if cur.rowcount and cur.rowcount > 0:
                        inserted_ops.append(op)
                except Exception:
                    continue
        return inserted_ops

    def query_operations(
        self,
        *,
        address_ids: Optional[list[int]] = None,
        chains: Optional[list[str]] = None,
        op_types: Optional[list[str]] = None,
        start_ts: Optional[dt.datetime] = None,
        end_ts: Optional[dt.datetime] = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        self.init()
        clauses: list[str] = []
        params: list[object] = []

        if address_ids:
            clauses.append(f"o.address_id IN ({','.join('?' for _ in address_ids)})")
            params.extend(address_ids)
        if chains:
            clauses.append(f"o.chain IN ({','.join('?' for _ in chains)})")
            params.extend(chains)
        if op_types:
            clauses.append(f"o.op_type IN ({','.join('?' for _ in op_types)})")
            params.extend(op_types)
        if start_ts:
            clauses.append("o.ts >= ?")
            params.append(start_ts.isoformat())
        if end_ts:
            clauses.append("o.ts <= ?")
            params.append(end_ts.isoformat())

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

        sql = f"""
        SELECT o.*, w.address, w.label, w.tags
        FROM operations o
        JOIN watch_addresses w ON w.id = o.address_id
        {where}
        ORDER BY o.ts DESC
        LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


