# Daily tour packages — playbook for the scheduled Claude task

Every day the flight check (GitHub Actions, ~09:17 Tbilisi) picks the 3 cheapest
destinations that were not featured in the last 7 days and writes them to
`packages.json` on the `data` branch. A scheduled Claude task (~10:40 Tbilisi) then
follows this playbook: hotels → prices → Canva visuals → post texts.

Everything the user reads is written **in Georgian**.

## 0. Make sure today's data exists

GitHub's scheduled runs are often hours late, so the data may still be from yesterday.
Check `date` in packages.json with the GitHub API (not raw.githubusercontent.com, which
is cached for ~5 minutes):

```bash
gh api "repos/LukaTadiashvili/Flight-Alerts/contents/packages.json?ref=data" --jq .content | base64 -d | jq -r .date
```

If it is not today's date (Asia/Tbilisi), ask for a fresh flight check, then poll the
same command every 60 seconds for up to 15 minutes until `date` is today:

```bash
gh api -X POST repos/LukaTadiashvili/Flight-Alerts/dispatches -f event_type=refresh_flights
```

Read packages.json and flights.json with the same `gh api .../contents/...?ref=data`
command from then on. If `gh` cannot reach the repository (403 or no access), say in
Georgian that the Flight-Alerts repository must be added to the scheduled task, and stop.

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

## 1b. Re-check the flight (Kiwi.com `search-flight`, if available)

Prices from section 1 can be hours old. For each item search Kiwi.com: `flyFrom` = origin
airport, `flyTo` = destination airport, `departureDate` / `returnDate` = `depart` / `return`
(dd/mm/yyyy), `adults` 1, `adults_hand_bags` [0], `currency` "USD", `sort` "price".
Convert the cheapest result to GEL with `rates.USD`.

* Kiwi price ≤ `flight_price_gel` + 10%: keep `flight_price_gel` (it is the real fare).
* Kiwi price higher by more than 10%, or no result: still use `flight_price_gel`, but write
  "⚠️ ფრენის ფასი გადაამოწმე" in the internal notes with both prices.
* Kiwi price lower: use the Kiwi price and its `bookingUrl`, and say so in the notes.

## 2. Hotels — prices from Booking.com, ratings from Tripadvisor

**Every hotel and apartment price comes from Booking.com (`accommodations_search`) — this is
mandatory.** Use only places that Booking.com returns with a price; never price a hotel from
Tripadvisor. The stay total is the Booking.com price **plus every charge marked
`included_in_display_price: false`** (environment fee, city tax, electricity fee, …): those are
paid at the property and belong to the cost. Name them in the notes column.
One search per item: `destination` = "<city>, <country>", `checkin_date` = `depart`,
`checkout_date` = `return`, `number_of_adults` = `hotel.guests`, `number_of_rooms` 1,
`currency` "USD", `user_country_code` "ge", `user_locale` "en",
`accommodation_types` from `hotel.types` (hotel→HOTEL, apartment→APARTMENT,
guesthouse→GUEST_HOUSE and BED_AND_BREAKFAST, resort→RESORT, villa→VILLA; never HOSTEL),
`meal_plan` breakfast_included / all_inclusive when `hotel.meals` asks for it,
`star_rating` = `hotel.stars` if set, `cancellation_type` free_cancellation if `free_cancel`,
`price` per night in USD derived from `price_min`/`price_max` as in the table below.
For the chosen hotels call `accommodations_room_search` to get the exact total for the stay,
the room type (must be a private double/twin room or a whole apartment), meals and the
booking link. Use that link as the Booking.com link in the notes.

Then look up each chosen hotel on **Tripadvisor** (`search_hotels` for the same city and
dates, match by name) for the Tripadvisor rating, review count and link. Apply `min_rating`
to the Tripadvisor rating (`min_rating` is on a 5-point scale; if the hotel is not on
Tripadvisor, accept a Booking.com score ≥ `min_rating` × 2) and `min_reviews` to the review
count of whichever site gave the rating.

If the Booking.com tools are missing, stop and say so (prices must come from Booking.com).
The Tripadvisor-only search below is kept for reference only.

### Tripadvisor-only search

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

First read row 1 of the Google Sheet (section 7): its USD rate, markup, insurance per day and
guests per room replace the values below when filled in, so the post and the sheet agree.

For each hotel (`total_usd` = the Booking.com stay total, or Tripadvisor's price + taxes):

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

## 7. Google Sheets log (Google Sheets connector, if available)

Spreadsheet `1IFxItVed70zRzZMSWgFL11XiyUpgsTFwHpKdB-VEbFY`, tab **"Claude Made Tours"**.
Never touch other tabs, row 1, row 2 or existing rows: only add new rows below the last
filled row.

* **Row 1 = the user's settings** (read them, never write them): `B1` USD rate,
  `D1` markup (a percentage, 20% = 0.2), `F1` insurance ₾ per day, `H1` guests per room.
  **Use these values for the prices of the day** (post, visual, notes) instead of
  `rates.USD`, `markup_percent`, `insurance_per_day` and `guests`, when they are filled in.
* **Row 2 = headers** (A…AQ). Data starts at row 3. One row **per hotel**, so the city's
  flight columns repeat.

For a new row number `n`, write plain values with `update_values` and formulas with
`update_formulas` (never type a computed number into a formula column):

| col | content | col | content |
|---|---|---|---|
| A | today, YYYY-MM-DD (Asia/Tbilisi) | W | Tripadvisor rating (5-point) |
| B | time now, HH:MM | X | Tripadvisor review count |
| C | "<ქალაქი> / <City>" | Y | km from centre |
| D | country in Georgian | Z | meals RO / BB / HB / AI |
| E | origin IATA | AA | free cancellation: კი / არა |
| F | destination IATA | AB | room total for the stay in USD (number) |
| G | `depart` | AC | `=$B$1` |
| H | `return` | AD | `=ABn*ACn` |
| I | nights (number) | AE | `=$H$1` |
| J | `=In+1` | AF | `=ADn/AEn` |
| K | airline out | AG | `=$F$1` |
| L | "W6 1234 · 20:20" out | AH | `=Jn*AGn` |
| M | airline back | AI | `=On+AFn+AHn` |
| N | flight no. + time back | AJ | `=$D$1` |
| O | ticket ₾ used in the price (number) | AK | `=CEILING(AIn*(1+AJn),5)` |
| P | Kiwi ₾ (number, or empty) | AL | `=AKn-AIn` |
| Q | ticket link | AM | Booking.com link |
| R | hotel name | AN | Tripadvisor link |
| S | type in Georgian (სასტუმრო, აპარტამენტი, აპარტ-სასტუმრო, სასტუმრო სახლი) | AO | Canva edit link |
| T | stars (number) | AP | notes (relaxed filters, flight price warning, …) |
| U | Booking.com score (10-point) | AQ | status: leave empty — the user fills it in |
| V | Booking.com review count | | |

**AR / AS — post text and internal notes (formulas, first hotel row of each city only):**
the hotel rows of one city are `a`…`b`. In row `a` write two `update_formulas` cells; leave
AR/AS empty in the other rows of the city. Each is a text formula joined with `&CHAR(10)&`,
so prices follow the sheet when the user changes a setting:

* AR (post): the post text of section 5, with the "from" price `MIN(AKa:AKb)` and each
  hotel line `"Ⓗ <hotel> ("&Wn&"★ Tripadvisor) "&AKn&" ₾"`, hotels ordered by price.
* AS (internal): title, flight line with `On`, then per hotel:
  `"• <hotel> — Booking "&Un&" ("&Vn&" შეფ.), Tripadvisor "&Wn&" ("&Xn&" შეფ.), "&Yn&" კმ ცენტრიდან"`,
  `"   ნომერი "&AEn&" კაცზე: $"&ABn&" ≈ "&TEXT(ADn,"0")&"₾ → 1 კაცზე "&TEXT(AFn,"0")&"₾"`,
  `"   თვითღირებულება: ბილეთი "&On&" + სასტუმრო "&TEXT(AFn,"0")&" + დაზღვევა "&AHn&" = "&TEXT(AIn,"0")&"₾ → კლიენტს: "&AKn&"₾ (+"&TEXT(ALn,"0")&"₾, ნამატი "&TEXT(AJn,"0%")&")"`,
  the Booking and Tripadvisor links (`AMn`, `ANn`) and `IF(APn="","","   ℹ️ "&APn)`;
  finally the Canva link. See rows 3, 7 and 11 of the tab for working examples.
* Double any `"` inside the texts. Read AR/AS back after writing: the values must be the
  texts you send to Telegram.

Numbers as plain numbers (no ₾ or $ sign). Leave a cell empty when the value is unknown.
After writing, read back AK of the new rows: it must equal the client prices in the post.
If the connector is missing, say so in the final message and continue.

## 8. Telegram (one message set per city)

When a city's visual is committed:

1. `export-design` the copy as PNG and take the download URL.
2. Send a `package_post` event to the repository; a GitHub workflow forwards it to the
   user's Telegram (photo, then the post text, then the internal notes):

```
cat > /tmp/payload.json <<'JSON'
{"event_type":"package_post","client_payload":{
  "city":"<City>",
  "photo_url":"<PNG download URL>",
  "post_text":"<the post text from section 5, exactly as it should be posted>",
  "internal_text":"<the internal notes from section 6 for this city, plain text, with the Canva and Booking.com links>"}}
JSON
gh api -X POST repos/LukaTadiashvili/Flight-Alerts/dispatches --input /tmp/payload.json
```

Build the JSON with a proper encoder (e.g. `python3 -c 'import json,sys; ...'`) so quotes and
new lines in the texts are escaped. Keep the internal text under ~8000 characters.
If `gh api` is refused for lack of access, call the `add_repo` tool for
LukaTadiashvili/Flight-Alerts and retry once. If it still fails, say so in the final message.
Only this one API call is allowed against the repository: no pushes, no other writes.

## 9. Final message

One Georgian message: for each city the Canva edit link, the post text in a code block,
then the internal sheet; then whether the Sheets rows and the Telegram messages went out.
Mention anything skipped or relaxed. No other commentary.
