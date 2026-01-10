from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from eth_utils import is_address, to_checksum_address  # type: ignore

from ..data_sources.covalent import fetch_covalent_address_transactions
from ..data_sources.hyperliquid import fetch_hyperliquid_user_fills, fetch_hyperliquid_user_state
from ..notifications.telegram import format_op_message, get_telegram_config, send_telegram_message
from .models import Operation
from .storage import SmartMoneyStore


EVM_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")


@dataclass(frozen=True)
class PreviewResult:
    chain: str
    address: str
    ops: list[Operation]
    source: str


def normalize_input_address(chain: str, address: str) -> str:
    raw = (address or "").strip()
    if chain == "hyperliquid":
        # Hyperliquid uses EVM-like addresses for users; accept 0x... lowercase
        return raw

    # EVM chains
    if EVM_RE.match(raw) and is_address(raw):
        return to_checksum_address(raw)
    return raw


def preview_operations(chain: str, address: str, *, limit: int = 50) -> PreviewResult:
    if chain == "hyperliquid":
        ops = fetch_hyperliquid_user_fills(address, limit=limit)
        return PreviewResult(chain=chain, address=address, ops=ops, source="Hyperliquid /info userFills")

    # chain is like evm:42161 etc
    if chain.startswith("evm:"):
        chain_id = int(chain.split(":", 1)[1])
        ops = fetch_covalent_address_transactions(chain_id, address, limit=limit)
        return PreviewResult(chain=chain, address=address, ops=ops, source=f"Covalent transactions_v3 (chain_id={chain_id})")

    return PreviewResult(chain=chain, address=address, ops=[], source="unknown")


def get_hyperliquid_state_and_fills(user: str, *, fills_limit: int = 2000) -> tuple[dict, list[Operation]]:
    state = fetch_hyperliquid_user_state(user)
    fills = fetch_hyperliquid_user_fills(user, limit=fills_limit)
    return state, fills


def confirm_add_to_library(
    store: SmartMoneyStore,
    *,
    chain: str,
    address: str,
    label: str | None,
    tags: str | None,
    ops: list[Operation],
) -> int:
    address_id = store.upsert_address(chain=chain, address=address, label=label, tags=tags, enabled=True)
    store.insert_operations(address_id, ops)
    store.set_last_synced(address_id, dt.datetime.utcnow())
    return address_id


def sync_address(store: SmartMoneyStore, *, address_row: dict[str, object], limit: int = 200) -> int:
    address_id = int(address_row["id"])
    chain = str(address_row["chain"])
    address = str(address_row["address"])
    label = str(address_row.get("label") or "") or None
    notify_enabled = int(address_row.get("notify_enabled") or 0) == 1

    # For v1 we fetch recent and dedupe by op_key; later we can use last_synced for incremental APIs.
    preview = preview_operations(chain, address, limit=limit)
    inserted_ops = store.insert_operations_returning(address_id, preview.ops)
    store.set_last_synced(address_id, dt.datetime.utcnow())

    if notify_enabled and inserted_ops:
        # Only send if Telegram is configured; otherwise silently skip.
        if get_telegram_config() is not None:
            # Send up to N newest operations to avoid spam.
            for op in inserted_ops[:10]:
                try:
                    send_telegram_message(format_op_message(address, label, op))
                except Exception:
                    # Do not fail sync if Telegram is down.
                    pass

    return len(inserted_ops)


