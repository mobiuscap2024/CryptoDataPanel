from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class Operation:
    op_key: str
    chain: str
    ts: dt.datetime
    op_type: str
    asset: str
    amount: float | None
    direction: str | None  # IN/OUT/BUY/SELL/etc.
    tx_id: str | None
    link: str | None
    meta_json: str  # raw JSON (string) for audit/debug


