"""Daily "tour packages": the cheapest destinations of the day, for social media posts.

Once a day (first check after 06:00 Tbilisi time) the 3 cheapest destination cities
are picked — cheapest qualifying round trip per city, under the price limit — skipping
cities that were already featured in the last 7 days. The result is written to
packages.json; a scheduled Claude task then adds hotels and makes the Canva visuals.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from .combine import best_per_destination
from .export import arrival, typical_durations
from .models import Deal, Flight
from .places import Places, airline_name


def _leg(f: Flight | None, places: Places, typical: dict) -> dict | None:
    if f is None:
        return None
    dur = f.duration_min or typical.get((f.origin, f.destination))
    return {
        "from": f.origin, "to": f.destination, "date": f.depart.isoformat(),
        "time": f.dep_time or None,
        "arrive": arrival(places, f.origin, f.destination, f.depart, f.dep_time, dur) or None,
        "duration_min": dur, "airline": airline_name(f.airline), "flight_number": f.flight_number or None,
        "transfers": f.transfers, "price_gel": round(f.price_gel), "link": f.link or None,
    }


def package_item(d: Deal, places: Places, typical: dict) -> dict:
    city = places.city(d.destination)
    links = [{"label": "booking", "url": d.link}] if d.link else []
    links += [{"label": label.strip(), "url": url} for label, url in d.extra_links]
    return {
        "city_code": city,
        "city": places.name(d.destination),
        "country": places.country.get(d.destination, ""),
        "route": f"{d.origin}-{d.destination}/{d.return_from}-{d.return_to}",
        "depart_airport": d.origin, "destination_airport": d.destination,
        "return_from_airport": d.return_from, "return_airport": d.return_to,
        "depart": d.depart.isoformat(), "return": d.ret.isoformat(),
        "nights": d.nights, "days": d.nights + 1,
        "flight_price_gel": round(d.price_gel),
        "airlines": sorted({airline_name(a) for a in d.airlines if a}),
        "transfers": d.transfers,
        "outbound": _leg(d.out_leg, places, typical),
        "inbound": _leg(d.back_leg, places, typical),
        "dep_time": d.dep_time or None, "ret_time": d.ret_time or None,
        "flight_links": links,
        "source": d.source,
    }


def pick(deals: list[Deal], places: Places, max_price: float, today: date, featured: dict[str, str],
         per_day: int, no_repeat_days: int, min_days_ahead: int) -> list[Deal]:
    """Cheapest trip per city, cheapest cities first, without cities featured recently."""
    soon = today + timedelta(days=min_days_ahead)
    recent = {c for c, d in featured.items()
              if date.fromisoformat(d) > today - timedelta(days=no_repeat_days)}
    usable = [d for d in deals if d.depart >= soon]
    best = best_per_destination(usable, places, max_price)
    return [d for d in best if places.city(d.destination) not in recent][:per_day]


def update_packages(data_dir: Path, deals: list[Deal], flights: list[Flight], places: Places,
                    state: dict, cfg: dict, max_price: float, now: datetime,
                    hotel: dict | None = None) -> dict | None:
    """Pick today's packages (once a day) and write packages.json. Returns the payload.

    `hotel` are the hotel filters from the phone settings; they are refreshed in an
    existing packages.json on every run, so a change made later in the day still applies.
    """
    if not cfg.get("enabled", True):
        return None
    today = now.date()
    st = state.setdefault("packages", {})
    featured: dict[str, str] = st.setdefault("featured", {})
    path = data_dir / "packages.json"
    hotel = {**cfg.get("hotel", {}), **(hotel or {})}
    markup = hotel.get("markup_percent", cfg.get("markup_percent", 20))

    if st.get("date") == today.isoformat() or now.hour < int(cfg.get("pick_after_hour", 6)):
        # already picked today (or too early): keep the picks, refresh the hotel filters
        if path.exists():
            try:
                old = json.loads(path.read_text(encoding="utf-8"))
                if old.get("hotel") != hotel or old.get("markup_percent") != markup:
                    old["hotel"], old["markup_percent"] = hotel, markup
                    path.write_text(json.dumps(old, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            except (OSError, ValueError):
                pass
        return None

    chosen = pick(deals, places, max_price, today, featured, int(cfg.get("per_day", 3)),
                  int(cfg.get("no_repeat_days", 7)), int(cfg.get("min_days_ahead", 7)))
    typical = typical_durations(flights)
    payload = {
        "date": today.isoformat(),
        "generated": now.isoformat(timespec="minutes"),
        "max_price_gel": max_price,
        "markup_percent": markup,
        "hotel": hotel,
        "post": cfg.get("post", {}),
        "items": [package_item(d, places, typical) for d in chosen],
    }
    for d in chosen:
        featured[places.city(d.destination)] = today.isoformat()
    # forget cities featured long ago
    st["featured"] = {c: d for c, d in featured.items()
                      if date.fromisoformat(d) > today - timedelta(days=60)}
    st["date"] = today.isoformat()
    st["cities"] = [places.city(d.destination) for d in chosen]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload
