from __future__ import annotations

import datetime as dt
import json
import time

import requests

from ..http import HTTP
from ..smart_money.models import Operation


HYPERLIQUID_INFO_URL = "https://api.hyperliquid.xyz/info"


def _ms_to_dt(ms: int) -> dt.datetime:
    return dt.datetime.utcfromtimestamp(ms / 1000.0)


def _post_info(payload: dict, *, attempts: int = 4) -> object:
    """
    Hyperliquid occasionally resets connections; do a short exponential backoff retry.
    """
    last_err: Exception | None = None
    for i in range(attempts):
        try:
            return HTTP.post_json(HYPERLIQUID_INFO_URL, json_body=payload)
        except (requests.exceptions.RequestException, ConnectionError) as e:
            last_err = e
            # 0.3s, 0.6s, 1.2s, 2.4s
            time.sleep(0.3 * (2**i))
    if last_err:
        raise last_err
    return {}


def fetch_hyperliquid_user_fills(user: str, *, limit: int = 200) -> list[Operation]:
    """
    Fetch user fills from Hyperliquid without API key.

    Returns standardized Operation list.
    """
    payload = {"type": "userFills", "user": user}
    data = _post_info(payload)
    if not isinstance(data, list):
        return []

    ops: list[Operation] = []
    for item in data[:limit]:
        try:
            ms = int(item.get("time"))
            ts = _ms_to_dt(ms)
        except Exception:
            continue

        coin = str(item.get("coin", ""))
        side = str(item.get("side", ""))  # 'B' bid/buy, 'A' ask/sell (per observed responses)
        direction = "BUY" if side.upper() == "B" else ("SELL" if side.upper() == "A" else None)

        # Size is in base units
        try:
            amount = float(item.get("sz"))
        except Exception:
            amount = None

        tx_id = str(item.get("hash") or item.get("tid") or item.get("oid") or "")
        op_key = f"hl_fill:{item.get('tid') or tx_id or ms}"
        link = f"https://hyperliquid.xyz/trade/{user}"

        ops.append(
            Operation(
                op_key=op_key,
                chain="hyperliquid",
                ts=ts,
                op_type="PERP_FILL",
                asset=coin,
                amount=amount,
                direction=direction,
                tx_id=tx_id if tx_id else None,
                link=link,
                meta_json=json.dumps(item, ensure_ascii=False),
            )
        )

    ops.sort(key=lambda o: o.ts, reverse=True)
    return ops


def fetch_hyperliquid_user_state(user: str) -> dict:
    """
    Fetch current user state (positions, margins, account value) from Hyperliquid.
    """
    payload = {"type": "userState", "user": user}
    data = _post_info(payload)
    if isinstance(data, dict):
        return data
    return {}


