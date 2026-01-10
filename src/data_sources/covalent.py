from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any, Optional

from ..http import HTTP
from ..smart_money.models import Operation


CHAIN_EXPLORERS: dict[int, str] = {
    42161: "https://arbiscan.io/tx/",
    10: "https://optimistic.etherscan.io/tx/",
    8453: "https://basescan.org/tx/",
}


def _get_api_key() -> Optional[str]:
    # Prefer Streamlit secrets, but keep env var support for local runs.
    try:
        import streamlit as st  # type: ignore

        key = st.secrets.get("COVALENT_API_KEY")  # type: ignore[attr-defined]
        if key:
            return str(key)
    except Exception:
        pass

    return os.environ.get("COVALENT_API_KEY")


def _dir_for_address(addr: str, from_addr: str, to_addr: str) -> str | None:
    a = addr.lower()
    if from_addr and from_addr.lower() == a:
        return "OUT"
    if to_addr and to_addr.lower() == a:
        return "IN"
    return None


def fetch_covalent_address_transactions(chain_id: int, address: str, *, limit: int = 200) -> list[Operation]:
    """
    Fetch EVM L2 address transactions via Covalent.

    Note: Covalent API requires an API key.
    """
    key = _get_api_key()
    if not key:
        raise RuntimeError("Missing Covalent API key. Set st.secrets['COVALENT_API_KEY'] or env COVALENT_API_KEY.")

    base = "https://api.covalenthq.com/v1"
    url = f"{base}/{chain_id}/address/{address}/transactions_v3/"

    payload = HTTP.get_json(url, params={"key": key, "page-size": min(limit, 100), "page-number": 0})
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    items = data.get("items", []) if isinstance(data, dict) else []
    if not isinstance(items, list):
        return []

    ops: list[Operation] = []
    explorer = CHAIN_EXPLORERS.get(chain_id)

    for tx in items[:limit]:
        try:
            tx_hash = str(tx.get("tx_hash") or tx.get("txHash") or "")
            ts_str = tx.get("block_signed_at") or tx.get("blockSignedAt") or ""
            ts = dt.datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
        except Exception:
            continue

        from_addr = str(tx.get("from_address") or tx.get("fromAddress") or "")
        to_addr = str(tx.get("to_address") or tx.get("toAddress") or "")
        direction = _dir_for_address(address, from_addr, to_addr)

        # Native value: Covalent often provides value in wei as a string
        asset = "NATIVE"
        amount = None
        try:
            value_wei = tx.get("value") or "0"
            value_wei_i = int(str(value_wei))
            amount = value_wei_i / 1e18
            asset = "ETH"
        except Exception:
            pass

        op_key = f"covalent_tx:{chain_id}:{tx_hash}"
        link = (explorer + tx_hash) if (explorer and tx_hash) else None

        ops.append(
            Operation(
                op_key=op_key,
                chain=f"evm:{chain_id}",
                ts=ts.astimezone(dt.timezone.utc).replace(tzinfo=None),
                op_type="EVM_TX",
                asset=asset,
                amount=amount,
                direction=direction,
                tx_id=tx_hash or None,
                link=link,
                meta_json=json.dumps(tx, ensure_ascii=False),
            )
        )

    ops.sort(key=lambda o: o.ts, reverse=True)
    return ops


