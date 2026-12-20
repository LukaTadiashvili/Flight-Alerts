"""User settings that can be changed from the phone through an ntfy topic.

Send any of these to the settings topic (case-insensitive, Georgian works too):
    200            / max 200 / ზღვარი 200   → max round-trip price 200₾
    nights 3-7     / ღამე 3-7                → trip length
    direct         / პირდაპირი               → only direct flights
    transfers 1    / გადაჯდომა 1             → allow up to 1 transfer
    pause          / პაუზა                   → stop notifications
    resume         / ჩართვა                  → resume notifications
    quiet 0-9      / მშვიდი 0-9              → no notifications 00:00–09:00 (sent in the morning)
    quiet off      / მშვიდი გამორთვა         → notifications any time
    status         / სტატუსი                 → send current settings
    hotel {...}    / სასტუმრო {...}          → hotel filters for the daily packages (JSON, sent by the app)
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field


@dataclass
class Settings:
    max_price_gel: float = 220
    min_nights: int = 3
    max_nights: int = 7
    max_transfers: int = 1
    paused: bool = False
    quiet_from: int = 0      # quiet hours, Tbilisi time: no notifications from..to (to is exclusive)
    quiet_to: int = 9        # equal values = quiet hours off
    hotel: dict = field(default_factory=dict)   # hotel filters for the daily packages (see HOTEL_DEFAULTS)

    @classmethod
    def from_state(cls, defaults: dict, stored: dict | None) -> "Settings":
        s = cls(**{k: v for k, v in defaults.items() if k in cls.__dataclass_fields__ and k != "hotel"})
        hotel = {**HOTEL_DEFAULTS, **(defaults.get("hotel") or {})}
        for k, v in (stored or {}).items():
            if k == "hotel" and isinstance(v, dict):
                hotel.update({hk: hv for hk, hv in v.items() if hk in HOTEL_DEFAULTS})
            elif k in cls.__dataclass_fields__:
                setattr(s, k, v)
        s.hotel = hotel
        return s

    def is_quiet(self, hour: int) -> bool:
        a, b = int(self.quiet_from) % 24, int(self.quiet_to) % 24
        if a == b:
            return False
        return a <= hour < b if a < b else (hour >= a or hour < b)

    def to_dict(self) -> dict:
        return asdict(self)

    def describe(self) -> str:
        tr = "მხოლოდ პირდაპირი" if self.max_transfers == 0 else f"მაქს. {self.max_transfers} გადაჯდომა"
        state = "⏸ პაუზაზეა" if self.paused else "▶️ აქტიურია"
        return (f"{state}\n💰 ზღვარი: {self.max_price_gel:g}₾ (წასვლა+დაბრუნება)\n"
                f"🌙 {self.min_nights}–{self.max_nights} ღამე\n✈️ {tr}\n{self.quiet_text()}\n\n"
                + describe_hotel(self.hotel))

    def quiet_text(self) -> str:
        if int(self.quiet_from) % 24 == int(self.quiet_to) % 24:
            return "🔔 მშვიდი საათები: გამორთულია"
        return f"😴 მშვიდი საათები: {int(self.quiet_from):02d}:00–{int(self.quiet_to):02d}:00"


# Hotel filters for the daily tour packages (prices in GEL for the whole room).
HOTEL_DEFAULTS: dict = {
    "price_mode": "total",      # "night" = price_min/max per night, "total" = for the whole stay
    "price_min": 0,             # 0 = no minimum
    "price_max": 0,             # 0 = no maximum
    "min_rating": 3.5,          # Tripadvisor / Booking-style score, 0–5
    "min_reviews": 20,          # at least this many reviews (trust)
    "meals": "any",             # any | room_only | breakfast | all_inclusive
    "max_km": 3,                # from the city centre, 0 = any distance
    "types": ["hotel", "apartment", "guesthouse"],   # also: resort, villa
    "stars": [],                # e.g. [3, 4] — empty = any
    "free_cancel": False,       # only with free cancellation
    "pay_at_stay": False,       # only "pay at the hotel"
    "guests": 2,                # one room for 2, the price is split per person
    "options": 4,               # how many hotels per post
    "markup_percent": 20,       # client price = (flight + room / guests + insurance) × (1 + markup)
    "insurance_per_day": 1.5,   # travel insurance, GEL per person per day (days = nights + 1)
}
HOTEL_TYPES = ("hotel", "apartment", "guesthouse", "resort", "villa")
HOTEL_MEALS = ("any", "room_only", "breakfast", "all_inclusive")
MEAL_TEXT = {"any": "ნებისმიერი", "room_only": "კვების გარეშე (RO)", "breakfast": "საუზმით (BB)",
             "all_inclusive": "ყველაფერი ჩათვლით (AI)"}
TYPE_TEXT = {"hotel": "სასტუმრო", "apartment": "აპარტამენტი", "guesthouse": "საოჯახო/გესთჰაუსი",
             "resort": "კურორტი", "villa": "ვილა"}


def clean_hotel(raw: dict) -> dict:
    """Validate hotel filters coming from the app. Raises ValueError with a Georgian message."""
    if not isinstance(raw, dict):
        raise ValueError("სასტუმროს ფილტრი უნდა იყოს JSON ობიექტი")
    out: dict = {}

    def num(key: str, lo: float, hi: float, as_int: bool = False):
        if key not in raw:
            return
        try:
            v = float(raw[key])
        except (TypeError, ValueError):
            raise ValueError(f"«{key}» რიცხვი უნდა იყოს") from None
        if not lo <= v <= hi:
            raise ValueError(f"«{key}» უნდა იყოს {lo:g}–{hi:g}")
        out[key] = int(v) if as_int else v

    num("price_min", 0, 100000, True)
    num("price_max", 0, 100000, True)
    num("min_rating", 0, 5)
    num("min_reviews", 0, 100000, True)
    num("max_km", 0, 100)
    num("guests", 1, 6, True)
    num("options", 1, 10, True)
    num("markup_percent", 0, 300)
    num("insurance_per_day", 0, 100)
    if "price_mode" in raw:
        if raw["price_mode"] not in ("night", "total"):
            raise ValueError("ფასის რეჟიმი: night ან total")
        out["price_mode"] = raw["price_mode"]
    if "meals" in raw:
        if raw["meals"] not in HOTEL_MEALS:
            raise ValueError("კვება: " + ", ".join(HOTEL_MEALS))
        out["meals"] = raw["meals"]
    if "types" in raw:
        types = [t for t in raw["types"] if t in HOTEL_TYPES] if isinstance(raw["types"], list) else []
        if not types:
            raise ValueError("აირჩიე ერთი ტიპი მაინც (ჰოსტელი არ შედის)")
        out["types"] = types
    if "stars" in raw:
        if not isinstance(raw["stars"], list):
            raise ValueError("ვარსკვლავები სიად უნდა იყოს")
        out["stars"] = sorted({int(x) for x in raw["stars"] if str(x).isdigit() and 1 <= int(x) <= 5})
    for key in ("free_cancel", "pay_at_stay"):
        if key in raw:
            out[key] = bool(raw[key])
    lo, hi = out.get("price_min", 0), out.get("price_max", 0)
    if lo and hi and lo > hi:
        out["price_min"], out["price_max"] = hi, lo
    return out


def describe_hotel(h: dict) -> str:
    per = "ღამეში" if h.get("price_mode") == "night" else "ჯამში"
    lo, hi = h.get("price_min") or 0, h.get("price_max") or 0
    price = (f"{lo}–{hi}₾" if lo and hi else f"{hi}₾-მდე" if hi else f"{lo}₾-დან" if lo else "ნებისმიერი")
    stars = "★ " + ", ".join(map(str, h["stars"])) if h.get("stars") else "ვარსკვლავები: ნებისმიერი"
    km = f"ცენტრიდან ≤{h['max_km']:g} კმ" if h.get("max_km") else "ნებისმიერი მანძილი"
    extra = [x for x, on in (("უფასო გაუქმება", h.get("free_cancel")), ("გადახდა ადგილზე", h.get("pay_at_stay"))) if on]
    return (f"🏨 ფასი ({per}, ნომერი): {price}\n"
            f"⭐ შეფასება ≥{h.get('min_rating', 0):g}, მინ. {h.get('min_reviews', 0)} შეფასება · {stars}\n"
            f"🍳 კვება: {MEAL_TEXT.get(h.get('meals', 'any'), h.get('meals'))} · 📍 {km}\n"
            f"🏠 {', '.join(TYPE_TEXT.get(t, t) for t in h.get('types', []))}\n"
            f"👥 {h.get('guests', 2)} სტუმარი · {h.get('options', 4)} ვარიანტი · +{h.get('markup_percent', 20):g}%"
            f" · 🛡 დაზღვევა {h.get('insurance_per_day', 1.5):g}₾/დღე"
            + (f"\n✅ {', '.join(extra)}" if extra else ""))


HELP = ("ბრძანებები: «200» (ზღვარი ლარში), «ღამე 3-7», «პირდაპირი», "
        "«გადაჯდომა 1», «მშვიდი 0-9», «პაუზა», «ჩართვა», «სტატუსი»")

_NUM = r"(\d{2,5})"


def apply_command(settings: Settings, text: str) -> tuple[bool, str]:
    """Apply one command. Returns (understood, reply text)."""
    if m := re.fullmatch(r"\s*(?:hotel|hotels|სასტუმრო|სასტუმროები)\s*[:=]?\s*(\{.*\})\s*", text, re.S | re.I):
        try:
            update = clean_hotel(json.loads(m.group(1)))
        except json.JSONDecodeError:
            return False, "❓ სასტუმროს ფილტრი ვერ წავიკითხე (JSON)"
        except ValueError as exc:
            return False, f"❓ {exc}"
        settings.hotel = {**HOTEL_DEFAULTS, **(settings.hotel or {}), **update}
        return True, "✅ სასტუმროს ფილტრები განახლდა:\n" + describe_hotel(settings.hotel)

    t = text.strip().lower().replace("₾", " ").replace("gel", " ").replace("ლარი", " ").strip()

    if m := re.fullmatch(rf"(?:max|limit|price|ზღვარი|ფასი|მაქს)?\s*[:=]?\s*{_NUM}\s*", t):
        value = int(m.group(1))
        if not 20 <= value <= 10000:
            return False, f"❓ {value}₾ არარეალური ზღვარია"
        settings.max_price_gel = value
        return True, f"✅ ახალი ზღვარი: {value}₾"

    if m := re.fullmatch(r"(?:nights|days|ღამე|ღამეები|დღე|დღეები)\s*[:=]?\s*(\d{1,2})\s*[-–—]\s*(\d{1,2})", t):
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        if a < 1 or b > 30:
            return False, "❓ ღამეები 1–30 შუალედში უნდა იყოს"
        settings.min_nights, settings.max_nights = a, b
        return True, f"✅ მოგზაურობის ხანგრძლივობა: {a}–{b} ღამე"

    if t in ("quiet off", "მშვიდი გამორთვა", "მშვიდი არა", "მშვიდი off"):
        settings.quiet_from = settings.quiet_to = 0
        return True, "🔔 მშვიდი საათები გამორთულია — შეტყობინებები ნებისმიერ დროს"

    if m := re.fullmatch(r"(?:quiet|მშვიდი)\s*[:=]?\s*(\d{1,2})(?::00)?\s*[-–—]\s*(\d{1,2})(?::00)?", t):
        a, b = int(m.group(1)), int(m.group(2))
        if a > 24 or b > 24:
            return False, "❓ საათები 0–24 უნდა იყოს, მაგ. «მშვიდი 0-9»"
        settings.quiet_from, settings.quiet_to = a % 24, b % 24
        return True, f"✅ {settings.quiet_text()} — ამ დროს ნაპოვნ ფრენებს მერე გამოგიგზავნი"

    if t in ("direct", "პირდაპირი", "პირდაპირ"):
        settings.max_transfers = 0
        return True, "✅ მხოლოდ პირდაპირი ფრენები"

    if m := re.fullmatch(r"(?:transfers|stops|გადაჯდომა|გადაჯდომები)\s*[:=]?\s*(\d)", t):
        settings.max_transfers = int(m.group(1))
        return True, f"✅ მაქსიმუმ {settings.max_transfers} გადაჯდომა"

    if t in ("pause", "stop", "off", "პაუზა", "გაჩერება", "გამორთვა"):
        settings.paused = True
        return True, "⏸ შეტყობინებები შეჩერებულია. ჩასართავად გამოგზავნე «ჩართვა»"

    if t in ("resume", "start", "on", "ჩართვა", "გაგრძელება"):
        settings.paused = False
        return True, "▶️ შეტყობინებები ჩართულია"

    if t in ("status", "settings", "სტატუსი", "პარამეტრები", "?"):
        return True, "ℹ️ მიმდინარე პარამეტრები"

    return False, f"❓ ვერ გავიგე: «{text.strip()[:40]}». {HELP}"
