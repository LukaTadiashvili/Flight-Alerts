"""Send a finished package post to Telegram.

Run by .github/workflows/telegram-post.yml when the daily Claude task sends a
`package_post` repository_dispatch event. Reads the event payload and sends:

1. the visual (photo) with a short caption,
2. the ready-to-post text, as its own message so it is easy to copy whole,
3. the internal review notes (costs, margin, links), marked as not for posting.

The bot token and chat id come from GitHub Secrets; nothing is printed from the
payload, because the logs of this repository are public.
"""
from __future__ import annotations

import json
import os
import sys

import requests

API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 4000  # Telegram allows 4096 characters per message; keep a margin.


def chunks(text: str, limit: int = LIMIT) -> list[str]:
    """Split text into pieces under the Telegram limit, at line breaks when possible."""
    text = text.strip()
    parts: list[str] = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip("\n")
    if text:
        parts.append(text)
    return parts


def build_messages(payload: dict) -> tuple[str, list[str]]:
    """Return (photo caption, text messages) for one package payload."""
    city = (payload.get("city") or "").strip()
    post = (payload.get("post_text") or "").strip()
    internal = (payload.get("internal_text") or "").strip()
    caption = f"📸 {city} — მზა ვიზუალი\n⬇️ ① პოსტის ტექსტი  ② შენთვის გადასახედი"
    messages: list[str] = []
    if post:
        messages += chunks(post)
    if internal:
        messages += chunks("🔒 შენთვის — არ დადო პოსტში\n\n" + internal)
    return caption, messages


def call(token: str, method: str, **kwargs) -> dict:
    r = requests.post(API.format(token=token, method=method), timeout=60, **kwargs)
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if not data.get("ok"):
        # Never echo the token or the payload; the description is Telegram's own.
        raise RuntimeError(f"Telegram {method} failed: {r.status_code} {data.get('description', '')}")
    return data


def main() -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID secrets are not set.", file=sys.stderr)
        return 1
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        payload = json.load(f).get("client_payload") or {}

    caption, messages = build_messages(payload)
    photo_url = (payload.get("photo_url") or "").strip()
    if photo_url:
        try:
            img = requests.get(photo_url, timeout=60)
            img.raise_for_status()
            call(token, "sendPhoto", data={"chat_id": chat, "caption": caption},
                 files={"photo": ("post.png", img.content)})
        except Exception as e:  # still send the texts if the image fails
            print(f"Photo not sent: {type(e).__name__}", file=sys.stderr)
            messages.insert(0, caption + "\n⚠️ ფოტო ვერ გაიგზავნა — Canva-ს ბმული შიდა ნაწილშია.")
    for text in messages:
        call(token, "sendMessage", data={"chat_id": chat, "text": text,
                                         "disable_web_page_preview": "true"})
    print(f"Sent {len(messages)} message(s){' + photo' if photo_url else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
