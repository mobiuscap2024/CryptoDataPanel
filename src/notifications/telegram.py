from __future__ import annotations

import os
import textwrap
from dataclasses import dataclass
from typing import Optional

from ..http import HTTP
from ..smart_money.models import Operation


def _get_secret(key: str) -> Optional[str]:
    # Prefer Streamlit secrets when available.
    try:
        import streamlit as st  # type: ignore

        v = st.secrets.get(key)  # type: ignore[attr-defined]
        if v:
            return str(v)
    except Exception:
        pass
    return os.environ.get(key)


@dataclass(frozen=True)
class TelegramConfig:
    bot_token: str
    chat_id: str

    @property
    def send_message_url(self) -> str:
        return f"https://api.telegram.org/bot{self.bot_token}/sendMessage"


def get_telegram_config() -> Optional[TelegramConfig]:
    token = _get_secret("TELEGRAM_BOT_TOKEN")
    chat_id = _get_secret("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return None
    return TelegramConfig(bot_token=token, chat_id=chat_id)


def format_op_message(address: str, label: str | None, op: Operation) -> str:
    who = f"{label} ({address})" if label else address
    amt = "" if op.amount is None else f"{op.amount:g}"
    parts = [
        f"SmartMoney update",
        f"Address: {who}",
        f"Chain: {op.chain}",
        f"Time: {op.ts.isoformat()}Z",
        f"Type: {op.op_type}",
        f"Asset: {op.asset}",
    ]
    if op.direction:
        parts.append(f"Dir: {op.direction}")
    if amt:
        parts.append(f"Amt: {amt}")
    if op.link:
        parts.append(f"Link: {op.link}")
    return "\n".join(parts)


def send_telegram_message(text: str) -> None:
    cfg = get_telegram_config()
    if not cfg:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID (set in st.secrets or env).")

    # Telegram message length hard limit is 4096 chars; keep safe.
    text = textwrap.shorten(text, width=3800, placeholder="\n…")

    HTTP.post_json(
        cfg.send_message_url,
        json_body={
            "chat_id": cfg.chat_id,
            "text": text,
            "disable_web_page_preview": True,
        },
    )


