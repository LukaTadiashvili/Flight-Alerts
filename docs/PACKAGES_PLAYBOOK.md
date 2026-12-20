# Daily tour packages — playbook for the scheduled Claude task

Every day the flight check (GitHub Actions, ~09:17 Tbilisi) picks the 3 cheapest
destinations that were not featured in the last 7 days and writes them to
`packages.json` on the `data` branch. A scheduled Claude task (~10:40 Tbilisi) then
follows this playbook: hotels → prices → Canva visuals → post texts.

Everything the user reads is written **in Georgian**.

## 1. Read the data

* `https://raw.githubusercontent.com/LukaTadiashvili/Flight-Alerts/data/packages.json`
  * `date` must be today's date (Asia/Tbilisi). If it is older, or `items` is empty,
    report this in one short Georgian line and stop.
  * `items[]`: city, country, airports, `depart`/`return`, `nights`, `days`,
    `flight_price_gel` (both tickets, 1 person), legs with times and links, `flight_links`.
  * `hotel`: the hotel filters the user set in the app (see section 2).
  * `markup_percent`, `post` (luggage, payment methods, includes/excludes, contacts).
* `https://raw.githubusercontent.com/LukaTadiashvili/Flight-Alerts/data/flights.json`
  → `rates.USD` = GEL per 1 USD (use it for every conversion).

## 2. Hotels (Tripadvisor `search_hotels`)

One search per item: `location` = "<city>, <country>", `checkIn` = `depart`,
`checkOut` = `return`, `guests` = `hotel.guests`, `rooms` = 1, `limit` = 30,
`sortBy` = `PRICE_LOW_TO_HIGH`, `pricingMode` = `QUICK`. If a search times out, retry once.

Map the filters:

| `hotel` field | Tripadvisor |
|---|---|
| `types`: hotel | `hotelTypes` HOTELS |
| apartment | CONDO, SPECIALTY_LODGING |
| guesthouse | BB_AND_INN, PENSION |
| resort | RESORT, ALL_INCLUSIVE_RESORT |
| villa | VILLA, COTTAGE |
| (never) | HOSTEL — never include, never a dorm/shared room |
| `min_rating` | `minReviewScore` |
| `stars` [3,4] | `starRatings` THREE_STAR, FOUR_STAR (empty = no filter) |
| `meals` breakfast | `amenities` FREE_BREAKFAST |
| `meals` all_inclusive | `amenities` ALL_INCLUSIVE |
| `meals` room_only / any | no filter (label the offer "RO" for room_only) |
| `free_cancel` | `selectFreeCancellation` true |
| `pay_at_stay` | `selectPayAtStay` true |
| `price_min` / `price_max` (GEL, room) | `minPrice` / `maxPrice` in USD **per night**: divide by `rates.USD`; when `price_mode` = "total", also divide by `nights` |

Then filter the results yourself:

* total for the stay = `displayPrice` + `displayTaxesAndFees` (USD). Skip hotels without a price.
* `price_mode` "total": total in GEL within `price_min`..`price_max` (0 = no limit).
  `price_mode` "night": total ÷ nights within the limits.
* review count ≥ `min_reviews`; rating ≥ `min_rating`.
* distance from the city centre ≤ `max_km` (0 = any). Compute it from the hotel's
  lat/lon and the search's `searchGeoData` centre (haversine).
* a private room / whole apartment only (no dorm, no shared room, no hostel).

Keep the cheapest `hotel.options` hotels (prefer the closer one when prices are within 5%).
If fewer than 2 pass, relax `max_km` first (up to 2×), then `min_reviews` (halve it),
and say so in the internal sheet. If still none: skip that city and say why.

## 3. Prices

For each hotel:

```
room_gel   = total_usd × rates.USD
per_person = room_gel ÷ hotel.guests
insurance  = hotel.insurance_per_day × days          (days = nights + 1; 1.5 × 4 = 6₾)
cost       = flight_price_gel + per_person + insurance
client     = ceil(cost × (1 + markup_percent/100) ÷ 5) × 5
```

The visual and the post show the **client** price; the cheapest hotel gives the
"from" price. Only the internal sheet shows real costs.

## 4. Canva visual (always the same template)

* Copy the master template design **DAHeNCrHAcY** with `copy-design`. Never edit the
  master itself and never change the layout, fonts or colours: only photo, texts, title.
* City photo: run `create-design` (type instagram_post) with a brief like
  "full-bleed photo of <landmark>, <city>, no text, no logos", poll
  `get-create-design-async-job`, read the candidate design and take its image `mediaId`.
* `read-design` the copy with `open_transaction: true`, then one `edit-design-v2` with
  page `PBdDMVk2m6KvZfHk`:
  * `update_fill` on `LBT4NRKM4Hn7q9Nx` (asset_type image, the photo's media id, alt text);
    if the copy's photo element has another id, use the full-bleed image element at the back
    and keep it behind the gradient `LBN6S3s8S7mmgJ2n`.
  * `LBSZhcTdgxZ0dTtF` city in UPPERCASE English (`max_lines: 1`).
  * `LBt41rkLzMf4BQSC` country in English.
  * `LBf5NgnZWmgXnXFj` price card: only `"<client>₾"` (64, heavy) — no "1 პირზე" line.
  * `LBfBx1TNHl16jp56` dates: `"<d1> - <d2>\n"` (26, bold) + English month(s) (20, medium),
    e.g. "28 Feb - 3" / "Feb - Mar" when months differ.
  * `LByMzTMYWqHj8g5j`: `"<n+1> DAYS\n"` (26, bold) + `"<n> nights"` (20, medium) — days on top.
  * `LBj5gPjr9yKkNtPS`: `post.luggage` + "Luggage" (the backpack icon above it, media `MAHeP0pJmFM`, and the sun icon above DAYS, media `MAHeP807X-Q`, are part of the template; don't change them). `LBDK7Pn5bQhqgRGZ`: "KUTAISI"/"TBILISI" + "Airport".
  * `LBHKLcFxsXhfqynm` payment pill: `post.payment`.
  * `update_title`: "<City> <d1>-<d2> <Mon> — <client>₾".
* Look at the thumbnail. The overlap warnings for the gradient, the icon circles and the
  text on the photo are intended layering: commit with `commit_despite_warnings: true`.
  Fix real problems (wrapped city name, second-line labels turned bold) before committing.
* Delete nothing; the photo-source designs can stay.

## 5. Post text (Georgian, ready to paste)

```
🟢 <ქალაქი ქართულად> / <City>
🟢 ღირებულება: <min client> ₾-დან
🟢 <d1> <თვე> - <d2> <თვე> (<days> დღე / <nights> ღამე)

Ⓗ <hotel> (<rating> ★ Tripadvisor<, BB|RO|AI>) <client> ₾
...

ღირებულებაში შედის:
☑️ ავიაბილეთები <თბილისიდან|ქუთაისიდან> (ორივე მიმართულებით);
☑️ ხელბარგი (<luggage>);
☑️ სასტუმრო (ორადგილიანი ნომერი<, საუზმით>);
☑️ სამოგზაურო დაზღვევა.

ღირებულებაში არ შედის:
✖️ <each of post.excludes>.

⚠️ შენიშვნა:
■ ფასი მოცემულია ერთ ადამიანზე ორადგილიან ნომერში;
■ ფასი ცვალებადია, დაჯავშნამდე გადაამოწმეთ.

<post.contacts, if not empty>
#<City> #TripTo<City> #travel ✈️
```

## 6. Internal sheet (only for the user)

Per city: flight route, dates, times, airline, ticket price, ticket links; per hotel:
rating (review count), km from centre, room total in USD and GEL, per person,
insurance (per day × days), cost, client price and margin, a Booking.com search link
`https://www.booking.com/searchresults.html?ss=<hotel, city>&checkin=<depart>&checkout=<return>&group_adults=<guests>&no_rooms=1&group_children=0`
and the Tripadvisor link `https://www.tripadvisor.com/Hotel_Review-d<id>`.

## 7. Final message

One Georgian message: for each city the Canva edit link, the post text in a code block,
then the internal sheet. Mention anything skipped or relaxed. No other commentary.
