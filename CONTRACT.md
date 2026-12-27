# Tradeloft API contract

Frozen for 0.1. Fields may be added; none are renamed or removed. Clients must ignore fields they don't know.
Every sample below was captured from the demo server (invented companies).

## 1. Basics

- Base: `http://<server>:8720/api/v1`. JSON in, JSON out. Times are UTC ISO-8601 with `Z`; days are `YYYY-MM-DD`. Percentages are numbers in percent (`5.2` is 5.2%), money is a plain number in the instrument's `currency` (`INR`, `USD`).
- Errors: status 4xx or 5xx and `{"detail": "a sentence for people"}`. 401 = sign in again. 503 = a data source is down.
- **Sign in:** `POST /auth/login {"email","password","device"}` answers `{"token": "tls_…", "user": {…}}` and sets the cookie `tls`. Apps send `Authorization: Bearer tls_…`. The web app uses the cookie and must send the header `X-Tradeloft: 1` on every write.
- `GET /auth/state` (no sign-in): `{"needs_owner": false, "registration_open": false}`. `POST /auth/register {"email","password","name"}` makes the owner on a fresh server. `GET|PATCH /auth/me`, `POST /auth/password {"current","new"}`, `POST /auth/logout`, `POST /auth/logout-all`.
- API keys: `GET /keys`, `POST /keys {"name","scope":"full|read"}` (the secret `token` is shown once), `DELETE /keys/{id}`. `tlk_…` keys work for REST and MCP; `read` keys can't change anything. Keys, passwords, data sources and feeds need a signed-in person (`tls_…`): with a `tlk_…` key those answer 403.
- Everyone with an account shares one research room.

### Words used everywhere

| Field | Values |
|---|---|
| instrument `id` | `NSE:HAL`, `BSE:…`, `US:NVDA`, `IDX:NIFTY50`, `DRV:BRENT` |
| `kind` | `stock`, `etf`, `index`, `commodity`, `fx`, `rate`, `crypto` |
| `market` | `IN`, `US`, `WORLD` |
| trend `state` | `up`, `weakening`, `down`, `recovering`, `none` |
| horizon `h` | `1D`, `1W`, `1M`, `1Y` (kind `odds`), `5Y`, `10Y` (kind `case`) |
| horizon `lean` | `up`, `flat`, `down` |
| news `lean` | -2 to 2, or null while unread |
| evidence `status` | `open`, `holding`, `slipping`, `lifted` |
| fact `mark` | `checked`, `cited`, `differs`, `unproven` |
| alert `level` | `now` (rings), `today`, `digest` (only waits for the daily note: never unread, never rings) |
| task `status` | `queued`, `working`, `done`, `failed`, `cancelled` |
| pick `status` | `waiting`, `open`, `target`, `stopped`, `time`, `never` |

`GET /guide` returns the display names of trend states, horizons and watch kinds, and how good the methods are.

**Prices on one scale.** Every price that was saved earlier (a pick, a comparison, a decision, "since you added it", a watch level) is divided by the splits and bonuses since, before it's shown against today's price. A stock's `past.pct` includes its dividends; `past.bench` is the index, which doesn't (about 1.2% a year on NIFTY), so over years a lead looks a little bigger than it was. The odds compare price with price.
**Dates.** A pick's `d` is the session its prices come from, not the day it was worked out. A stock that is still an open pick isn't written down again: one idea counts once in the record.
**A pick today.** `now` on a pick is `null`, or `{"state": "off"|"in", "text"}` when prices since that close already ended its plan (`off`) or reached its entry (`in`). `1W` on tiles and sectors is five sessions.
**`notice`** on `GET /stocks/{id}` is `null` or `{"level": "watch"|"caution", "text"}`: `watch` = the exchange has it under surveillance (GSM, ASM, ESM, insolvency), `caution` = something a buyer should know first (over half its shares encumbered, futures ending, trade-for-trade or SME series).
**Metrics.** `issued` is new shares since the last yearly accounts, in %. When a share count can't be matched to a price after a split, `mcap`, `pe` and `pb` are `null` and `notes` says why.

### Shapes that repeat

**Quote** (may be null). `source` and `at` must be shown near the price: 
```json
{"price": 5065.29, "prev": 4812.0, "change": 253.29, "pct": 5.264, "open": 4813.13, "high": 5067.68, "low": 4813.13, "volume": 88104.862, "at": "2026-12-23T21:55:39Z", "age_s": 1, "source": "demo"}
```

**Instrument:** `{"id","symbol","name","kind","market","currency","sector","unit","groups"}`. `unit` is for commodities, such as "$ a barrel".

**Tile** = instrument + `quote` + short trend + 30 to 63 closes in `spark` + `past`:
```json
{"id": "NSE:TEJORA", "symbol": "TEJORA", "name": "Tejora Defence Systems", "kind": "stock", "market": "IN", "currency": "INR", "sector": "Capital Goods", "quote": {"price": 5065.29, "prev": 4812.0, "change": 253.29, "pct": 5.264, "open": 4813.13, "high": 5067.68, "low": 4813.13, "volume": 88104.862, "at": "2026-12-23T21:55:39Z", "age_s": 1, "source": "demo"}, "trend": {"state": "weakening", "word": "Uptrend weakening", "since": "2026-12-18", "for": 4, "against": 2, "move": null}, "spark": [4436.902], "past": {"1W": 8.1, "1M": 5.1}}
```

**Story:**
```json
{"n": 1, "title": "Tejora wins ₹2,140 crore order for coastal radars", "summary": "", "url": "https://example.com/news/1", "source": "Bombay Board", "at": "2026-12-23T21:19:39Z", "kind": "news", "copies": 1, "event": "order", "lean": 2, "why": "The order is about a fifth of a year's sales.", "read_by": "demo", "region": "in", "about": [{"id": "NSE:TEJORA", "name": "Tejora Defence Systems", "symbol": "TEJORA"}]}
```
`copies` counts other outlets with the same story.

**Horizon** (`chance` is odds out of 100 of beating a typical stock; null for 5Y and 10Y, which carry `case`):
```json
{"h": "1D", "over": "next trading day", "kind": "odds", "lean": "flat", "word": "No edge", "chance": 51.1, "why": [{"text": "Fell this week, and dips tend to be bought back", "way": "up", "size": 26}], "sure": "low", "range": {"low": 4700.278, "high": 4926.378, "low_pct": -2.322, "high_pct": 2.377, "typical_pct": 1.238}}
```
```json
{"h": "5Y", "over": "next 5 years", "kind": "business", "lean": "up", "word": "Worth holding on these numbers", "chance": null, "case": {"cases": {"bad": {"a_year": -0.1, "growth": 12.7, "price_paid": -12.1, "dividends": 0.8, "new_shares": -0.0, "exit_pe": 19.1, "worth": 4780.9}, "middle": {"a_year": 13.8, "growth": 19.7, "price_paid": -5.6, "dividends": 0.8, "new_shares": -0.0, "exit_pe": 27.3, "worth": 9184.99}, "good": {"a_year": 24.9, "growth": 25.7, "price_paid": -1.3, "dividends": 0.8, "new_shares": -0.0, "exit_pe": 34.1, "worth": 14615.19}}, "needs": {"for_return": 12.0, "growth": 17.8, "had": 27.7, "exit_pe": 27.3}, "own": false}, "why": [{"text": "8 of 8 business checks pass", "way": "up", "size": 3}, {"text": "Needs profit to grow 18% a year to return 12%; it did 28%", "way": "up", "size": 3}], "sure": "judgement", "range": {"low_pct": -0.1, "high_pct": 24.9, "mid_pct": 13.8, "a_year": true}}
```

**Alert:**
```json
{"n": 5, "at": "2026-12-23T18:43:39Z", "level": "today", "kind": "driver", "id": "DRV:BRENT", "symbol": "BRENT", "name": "Brent crude", "title": "Brent crude is up this week", "body": "Usually: Airlines down, Oil producers up, Paint makers down.", "link": "#/market", "watch": null, "read": false}
```
A quote's `prev`, `change` and `pct` are `null` when no trustworthy previous close is known (show a dash).

`link` is a web app route (`#/stock/NSE:HAL`, `#/page/<slug>`, `#/task/<id>`, `#/market`, `#/research`); apps map it to their own screens.

**Task:**
```json
{"id": 1, "prompt": "Go through Tejora's last two results calls. Is the order boo", "kind": "research", "stocks": [{"id": "NSE:TEJORA", "symbol": "TEJORA", "name": "Tejora Defence Systems"}], "agent": "claude", "status": "done", "worker": "Studio", "notes": [{"at": "2026-12-23T21:55:40Z", "text": "Plan: price first, then the order book, then who disagrees", "by": "Claude"}], "summary": "About half of it is. Signed orders cover three years of sale", "made": [{"kind": "page", "id": 1, "slug": "is-tejora-s-order-book-already-in-the-price", "title": "Is Tejora's order book already in the price?"}], "watch": null, "by": "Maya", "created_at": "2026-12-23T19:19:39Z", "started_at": "2026-12-23T19:25:39Z", "finished_at": "2026-12-23T19:55:39Z"}
```

**Page** (lists leave out `body`, `facts`, `sources`, `versions`):
```json
{"id": 1, "slug": "is-tejora-s-order-book-already-in-the-price", "kind": "report", "title": "Is Tejora's order book already in the price?", "stocks": [{"id": "NSE:TEJORA", "symbol": "TEJORA", "name": "Tejora Defence Systems"}], "status": "draft", "version": 1, "by": "Claude", "via": "mcp", "task": 1, "created_at": "2026-12-23T19:55:39Z", "updated_at": "2026-12-23T19:55:39Z", "marks": {"checked": 2, "cited": 1, "differs": 1, "unproven": 1}, "collections": [{"id": 1, "slug": "defence-and-shipbuilding", "name": "Defence and shipbuilding"}], "excerpt": "The price asks for a lot, and the order book covers about ha"}
```

**Evidence** ("duck"):
```json
{"n": 1, "id": "NSE:TEJORA", "side": "for", "text": "Earns more than 20% on its owners' money", "metric": "roe", "metric_name": "Return on equity", "unit": "%", "op": ">", "value": 20.0, "by_date": null, "horizon": "5Y", "weight": 3, "url": "", "status": "holding", "reading": 30.71, "checked_at": "2026-12-23T21:55:40Z", "by": "Maya", "via": "web", "created_at": "2026-12-23T21:55:40Z"}
```

## 2. Today and the market

`GET /today`: only what changed since the last visit. Reading it with a session marks the visit (30 minutes apart). With `kind: key` nothing is marked.
```json
{"since": "2026-12-23T04:55:39Z", "session": {"state": "open", "label": "Demo market: invented companies, made-up prices", "next_open": null}, "regime": {"label": "Uptrend", "size": 1.0, "vix": 16.52, "fear": "normal", "close": 25526.0, "d": "2026-12-23", "ema50": 25187.2, "sma200": 24502.9, "text": "NIFTY is above its 50-day average (rising) and above its 200"}, "tape": ["…"], "turns": ["…"], "moved": ["…"], "news": ["…"], "coming": ["…"], "alerts": ["…"], "drafts": ["…"], "slipping": ["…"], "drivers": ["…"], "following": 19, "quiet": 10, "tasks": ["…"]}
```
`tape` tiles; `turns` `{"id": "IDX:NASDAQ", "name": "Nasdaq Composite", "symbol": "NASDAQ", "d": "2026-12-23", "was": "recovering", "state": "up", "word": "Uptrend", "price": 25030.0}`; `moved` tiles with `text` (why) and `times` (against a normal day); `news` stories; `coming` `{"id": "NSE:SUVARNA", "d": "2026-12-28", "kind": "dividend", "title": "Dividend 14.00 a share", "url": "", "source": "demo", "name": "Suvarna Point Finance", "symbol": "SUVARNA"}`; `alerts`; `drafts` `{"id": 1, "slug": "is-tejora-s-order-book-already-in-the-price", "title": "Is Tejora's order book already in the price?", "kind": "report", "by": "Claude", "at": "2026-12-23T19:55:39Z"}`; `slipping` evidence; `drivers` (see market); `tasks`.

The last line of the screen is always "Nothing else changed in the other {quiet} you follow."

`GET /market`: `when` (the day the prices belong to, in words: `today`, `yesterday`, `on 18 Dec`; use it instead of writing "today", also in `GET /lists/{n}`), `session`, `tape` (instruments with quotes), `regime`, `movers {up, down}`, plus
```json
{"breadth": {"up": 61, "down": 37, "same": 0, "at": "2026-12-23T21:55:39Z", "above50": 57, "above200": 62, "looked": 98, "states": {"up": 52, "weakening": 10, "recovering": 7, "down": 29}}, "ripple": {"tested": 1161, "held": 82, "weeks": 261, "span": "Dec 2021 to Dec 2026", "myths": [{"driver": "DRV:USDINR", "name": "IT services", "claim": "A weaker rupee lifts IT companies", "beta": -0.556, "t": -1.7}]}, "valuation": {"pe": null, "pb": null, "yield": null}}
{"sectors": [{"id": "IDX:NIFTYMETAL", "name": "Metal", "quote": {"price": 10808.0, "prev": 10740.0, "change": 68.0, "pct": 0.633, "open": 10750.63, "high": 10834.28, "low": 10746.51, "volume": 18193.684, "at": "2026-12-23T21:55:39Z", "age_s": 1, "source": "demo"}, "past": {"1W": 1.8, "1M": -0.1, "3M": -3.9, "1Y": 28.0}, "trend": "down", "since": "2026-11-18"}]}
{"drivers": [{"id": "IDX:NASDAQ", "name": "Nasdaq Composite", "kind": "index", "unit": "", "week_pct": 4.61, "links": [{"driver": "IDX:NASDAQ", "target": "basket:it-services", "name": "IT services", "members": ["NSE:QUILLON"], "beta": 0.31, "t": 7.7, "lag": 1, "why": "Their customers are American, and so is much of their sales.", "direct": true, "usual_pct": 1.43}], "size": 1.43}]}
```
`usual_pct` is what a week like this one usually does to that group (`beta` × the driver's week); `lag` is in weeks, 0 means the same week.

`GET /search?q=` finds everything: `{"stocks": [instrument], "pages": [], "collections": [], "comparisons": []}`. A name nobody stored yet is looked up on the web.

## 3. Stocks

`GET /stocks/{id}`: the whole stock page in one call. Keys: `instrument`, `quote`, `trend`, `view`, `company`, `peers`, `explain`, `news`, `ripple`, `next`, `past_events`, `ducks`, `on_lists`, `alerts`, `pages`, `decisions`, `why_it_matters` (for commodities and foreign indices: whom they move).
```json
{"trend": {"state": "weakening", "word": "Uptrend weakening", "since": "2026-12-18", "days": 3, "price_then": 4643.102, "move": 3.638, "for": 4, "against": 2, "early": {"way": "down", "since": "2026-12-15", "text": "Early sign: Supertrend turned down on 2026-12-15. Wrong abou"}, "d": "2026-12-23", "checks": [{"key": "close50", "name": "Close against its 50-day average", "way": "flat", "text": "-1.3% from 4,875.69"}], "turns": [{"d": "2025-12-17", "was": "up", "state": "weakening", "price": 4307.9}], "strip": [["2025-12-04"]], "note": "", "id": "NSE:TEJORA"}}
{"view": {"d": "2026-12-23", "price": 4812.0, "past": {"1D": {"pct": 0.12, "bench": -0.42, "a_year": null, "from": "2026-12-22"}, "1W": {"pct": -2.12, "bench": 1.89, "a_year": null, "from": "2026-12-16"}, "1M": {"pct": -0.48, "bench": 0.9, "a_year": null, "from": "2026-11-23"}, "1Y": {"pct": 13.29, "bench": 11.97, "a_year": null, "from": "2025-12-23"}, "5Y": {"pct": 303.66, "bench": 64.08, "a_year": 32.2, "from": "2021-12-23"}, "10Y": {"pct": 1003.47, "bench": 56.28, "a_year": 27.1, "from": "2017-01-13"}}, "swing": {"now_pct": 29.8, "year_pct": 27.4}, "worst_fall": {"pct": -26.0, "from": "2025-08-14", "to": "2026-06-01"}, "health": [{"key": "roe", "text": "Earns over 15% on shareholders' money", "ok": true, "value": 30.7}], "horizons": ["Horizon × 6"]}}
{"company": {"have": true, "metrics": {"mcap": {"value": 738639278630.679, "label": "Market value", "unit": "money", "about": "Price times shares"}, "pe": {"value": 36.386, "label": "P/E", "unit": "x", "about": "Price against the last four quarters' profit"}, "pb": {"value": 10.494, "label": "P/B", "unit": "x", "about": "Price against book value"}}, "years": [{"period": "2022-03-31", "sales": 45904877842.177, "profit": 7438506438.493, "cash": 5127030609.178, "debt": 543780470.676, "equity": 27189023533.803}], "quarters": [{"period": "2025-06-30", "sales": 20499887587.481, "profit": 4107890503.526, "cash": null, "debt": null, "equity": null}], "currency": "INR", "basis": "four quarters to 2026-09-30", "bank": false, "source": "demo", "converted": false, "note": ""}}
{"explain": {"text": "+5.3% today. NIFTY 500 is +0.5%, which explains about +0.3 p", "pct": 5.264, "own": 4.93, "times": 3.3, "parts": [{"id": "IDX:NIFTY500", "name": "NIFTY 500", "pct": 0.54, "part": 0.33, "beta": 0.61}], "stories": ["Story"]}}
{"ripple": [{"driver": "DRV:GOLD", "name": "Gold", "through": "Jewellers", "beta": 0.11, "t": 3.4, "lag": 0, "why": "Stock on hand gains value, though fewer grams are sold.", "direct": true, "week_pct": 0.34, "usual_pct": 0.04}]}
```
`trend.strip` is the last years of trend as `[day, state]` changes. `view` is null for anything without enough history.

- `GET /stocks/{id}/chart?span=1M|3M|6M|1Y|3Y|5Y|10Y`: `bars` are `[day, open, high, low, close, volume]`, `s50`/`s200` the averages (null at the start). With `"live": true` the last bar is today so far: `s50`, `s200` and `strip` cover finished days only, so they are one shorter, `turns`, `strip`, `events`. `span=1D` answers `{"points": [{"t": unix, "c": price}], "prev": …}`.
- `GET /stocks/{id}/what-if?growth=18&exit_pe=30`: the two long horizons with your own numbers.
- `GET /stocks/{id}/plan?capital=&risk_pct=&entry=&stop=&target=` (Indian stocks only):
```json
{"setup": "manual", "label": "your levels", "trigger": 4812.0, "stop": 4547.4, "target": 5341.2, "risk": 264.6, "r": 2.0, "stop_rule": "2 ATR under the entry", "valid_until": null, "holding_days": 15, "entry_type": "price", "id": "NSE:TEJORA", "risk_pct": 5.5, "quantity": 3, "capital": 100000, "puts_in": 14436.0, "loses_at_stop": 793.8, "makes_at_target": 1587.6, "charges_pct": 0.32, "market_size": 1.0, "odds": {"target_first": 11.8, "stop_first": 42.3, "neither": 45.9, "average_r": -0.0, "with_trend": {"target_first": 17.3, "stop_first": 33.8, "average_r": 0.23}, "break_even": 33, "note": "Replayed from its own last year with the year's rise taken o"}, "history": null, "setup_today": false}
```
- `GET /quotes?ids=NSE:HAL,US:NVDA`: `{"quotes": {id: Quote}}`.

## 4. Comparing

`GET /compare?stocks=NSE:TEJORA,NSE:KAVSHIP&span=1Y` (2 to 8). One item shown; `lines` is total return from 0 on shared days, `{"start": day, "shortened": bool, "series": {id: [[day, percent], …]}}`.
```json
{"ids": ["NSE:TEJORA", "NSE:KAVSHIP"], "items": [{"id": "NSE:TEJORA", "symbol": "TEJORA", "name": "Tejora Defence Systems", "kind": "stock", "market": "IN", "currency": "INR", "sector": "Capital Goods", "unit": "", "groups": ["nifty50", "nifty500"], "trend": {"state": "weakening", "word": "Uptrend weakening", "since": "2026-12-18", "days": 3, "for": 4, "against": 2, "move": 4.4771702510420175, "early": {"way": "down", "since": "2026-12-17", "text": "Early sign: Supertrend turned down on 2026-12-17. Wrong about half the time."}}, "horizons": ["Horizon"], "past": {"1D": {"pct": 0.25, "bench": -0.42, "a_year": null, "from": "2026-12-22"}, "1W": {"pct": -2.12, "bench": 1.89, "a_year": null, "from": "2026-12-16"}, "1M": {"pct": 0.83, "bench": 0.9, "a_year": null, "from": "2026-11-23"}, "1Y": {"pct": 24.78, "bench": 11.97, "a_year": null, "from": "2025-12-23"}, "5Y": {"pct": 497.39, "bench": 64.08, "a_year": 43.0, "from": "2021-12-23"}, "10Y": {"pct": 2535.6, "bench": 56.28, "a_year": 38.7, "from": "2017-01-13"}}, "swing": {"now_pct": 32.2, "year_pct": 28.3}, "worst_fall": {"pct": -24.2, "from": "2022-02-07", "to": "2022-05-23"}, "metrics": {"mcap": {"value": 738639278630.6792, "label": "Market value", "unit": "money", "about": "Price times shares"}, "pe": {"value": 36.386, "label": "P/E", "unit": "x", "about": "Price against the last four quarters' profit"}, "pb": {"value": 10.4938, "label": "P/B", "unit": "x", "about": "Price against book value"}, "roe": {"value": 30.7111, "label": "Return on equity", "unit": "%", "about": "Yearly profit against shareholders' money"}, "margin": {"value": 21.6588, "label": "Net margin", "unit": "%", "about": "Profit out of each 100 of sales"}, "yield": {"value": 0.8094, "label": "Dividend yield", "unit": "%", "about": "Last 12 months' dividends against the price"}, "sales_3y": {"value": 18.5333, "label": "Sales growth, 3 years", "unit": "% a year", "about": ""}, "profit_3y": {"value": 27.6577, "label": "Profit growth, 3 years", "unit": "% a year", "about": ""}, "dilution": {"value": 0.0, "label": "Share count, 3 years", "unit": "% change", "about": "More shares means each owns less"}, "sales_yoy": {"value": 24.0352, "label": "Sales, latest quarter", "unit": "% on last year", "about": ""}, "profit_yoy": {"value": 19.9244, "label": "Profit, latest quarter", "unit": "% on last year", "about": ""}, "roce": {"value": 38.0873, "label": "Return on capital", "unit": "%", "about": "Operating profit against capital in use"}, "op_margin": {"value": 30.9627, "label": "Operating margin", "unit": "%", "about": "Operating profit out of each 100 of sales"}, "debt_equity": {"value": 0.02, "label": "Debt to equity", "unit": "x", "about": "Borrowings against shareholders' money"}, "cover": {"value": 228.5239, "label": "Interest cover", "unit": "x", "about": "How many times operating profit pays the interest"}, "fcf_yield": {"value": 0.9276, "label": "Free cash yield", "unit": "%", "about": "Cash left after spending, against market value"}, "cash_profit": {"value": 100.2215, "label": "Cash against profit", "unit": "%", "about": "Operating cash over net profit, 3 years: under 70 is a warning"}, "pe_median": {"value": 31.4455, "label": "Its usual P/E", "unit": "x", "about": "Median of the last years"}}, "health": [{"key": "roe", "text": "Earns over 15% on shareholders' money", "ok": true, "value": 30.7}, {"key": "profit_3y", "text": "Profit grew over 8% a year", "ok": true, "value": 27.7}, {"key": "sales_3y", "text": "Sales grew over 8% a year", "ok": true, "value": 18.5}, {"key": "dilution", "text": "Didn't issue many new shares", "ok": true, "value": 0.0}, {"key": "roce", "text": "Earns over 15% on all capital", "ok": true, "value": 38.1}, {"key": "debt_equity", "text": "Borrows less than it owns", "ok": true, "value": 0.0}, {"key": "cash_profit", "text": "Profit arrives as cash", "ok": true, "value": 100.2}, {"key": "cover", "text": "Interest is easy to pay", "ok": true, "value": 228.5}], "basis": "four quarters to 2026-09-30", "split": {"years": 3, "total": 37.9, "profit": 27.7, "price_paid": 8.9, "dividends": 1.4}, "news": {"up": 2, "down": 0, "flat": 0}, "ripple": [], "next": {"id": "NSE:TEJORA", "d": "2027-01-11", "kind": "results", "title": "Results for the December quarter", "url": "", "source": "demo"}}], "best": {"1D": {"id": null, "why": "Too close to call"}, "1W": {"id": null, "why": "Too close to call"}, "1M": {"id": null, "why": "Too close to call"}, "1Y": {"id": null, "why": "Too close to call"}, "5Y": {"id": "NSE:TEJORA", "why": "14% a year in the middle case, ahead by more than 3 points a year"}, "10Y": {"id": "NSE:TEJORA", "why": "12% a year in the middle case, ahead by more than 3 points a year"}}, "table": [{"key": "pe", "label": "P/E", "unit": "x", "about": "Price against the last four quarters' profit", "values": {"NSE:TEJORA": 36.386, "NSE:KAVSHIP": 34.4089}, "place": {"NSE:TEJORA": 0, "NSE:KAVSHIP": 100}}, {"key": "pb", "label": "P/B", "unit": "x", "about": "Price against book value", "values": {"NSE:TEJORA": 10.4938, "NSE:KAVSHIP": 7.9817}, "place": {"NSE:TEJORA": 0, "NSE:KAVSHIP": 100}}], "correlation": {"pairs": [{"a": "NSE:TEJORA", "b": "NSE:KAVSHIP", "r": 0.28, "days": 253}], "note": "1 means they move as one, 0 that they have nothing to do with each other."}, "lines": {"start": "2025-12-24", "asked": "2025-12-24", "shortened": false, "series": {"NSE:TEJORA": [["2025-12-24", 0.0], ["2025-12-25", 1.05]], "NSE:KAVSHIP": [["2025-12-24", 0.0], ["2025-12-25", 4.49]]}}, "span": "1Y", "same_currency": true}
```
`best[h].id` is null when the lead is smaller than the noise; show `why`. Never invent an overall score.

Saved: `GET /comparisons`, `GET /comparisons/{n}` (adds `live`, the answer of `/compare`), `POST /comparisons {"stocks","name","question","cells":[{"question","stock","text","url"}],"verdict","picks":{"1Y":id},"collection"}`, `PATCH /comparisons/{n}`, `POST /comparisons/{n}/keep`.
```json
{"id": 1, "name": "Three ways to own the defence and power build-out", "question": "Which of these three is worth its price for the next five ye", "stocks": [{"id": "NSE:TEJORA", "symbol": "TEJORA", "name": "Tejora Defence Systems", "then": 5065.29, "now": 5065.29, "since_pct": 0.0}], "cells": [{"q": "Who pays them?", "id": "NSE:TEJORA", "text": "The government, nine orders in ten.", "url": "https://example.com/tejora/annual-report", "by": "Claude"}], "verdict": "Tejora is the best business and Vindhor has the safest custo", "verdict_by": "Claude", "picks": {"5Y": "NSE:TEJORA"}, "status": "draft", "by": "Claude", "via": "mcp", "created_at": "2026-12-23T18:55:39Z", "updated_at": "2026-12-23T18:55:39Z"}
```

## 5. Picks and the screener

`GET /picks?lens=swing|year&sector=&capital=`: at most three. No picks is normal; show `why_none` and `near`.
```json
{"lens": "swing", "name": "Days to weeks", "d": "2026-12-23", "looked": 98, "why_none": "", "near": [{"id": "NSE:KESARBK", "symbol": "KESARBK", "name": "Kesar Valley Bank", "score": 88, "missing": "Results in 3 trading days"}], "funnel": [["Stocks read", 497], ["…", 3]], "picks": [{"id": "NSE:VARUNENG", "symbol": "VARUNENG", "name": "Varuna Engineering", "sector": "Capital Goods", "score": 94, "detail": {"total": 94, "grade": "A", "parts": {"trend": 35, "strength": 20, "setup": 16, "momentum": 10, "liquidity": 8, "volatility": 5}, "minus": [], "event_in": null}, "price": 262.5, "why": ["Pullback to the 20 EMA in an uptrend"], "against": ["This setup worked 4 of 9 times on this stock (too few to mea"], "wrong_if": ["It closes under 250.10"], "trend": "up", "past": {"1D": 1.4, "1W": 1.8, "1M": 8.0, "1Y": 68.5}, "chance": 52.0, "quote": "Quote", "plan": "as /plan, null for year", "spark": [1, 2]}], "record": "as below"}
```
`GET /picks/record?lens=`
```json
{"made": 59, "finished": 36, "beat_nifty": 16, "average": 1.72, "average_nifty": 0.77, "worst": -6.11, "days": 45, "days_with_nothing": 14, "enough": true, "note": "", "items": [{"n": 59, "d": "2026-12-24", "lens": "year", "id": "NSE:VINDHOR", "symbol": "VINDHOR", "name": "Vindhor Cables", "rank": 3, "score": 72.0, "price": 7495.36, "status": "open", "closed_on": null, "result": null, "bench_result": null, "now_pct": 0.0}]}
```
While `enough` is false show `note` instead of an average.

`POST /screen {"rules": {"trend": "up", "setup": "any", "pe": "<25", "return_1M": ">5"}, "sort": "chance_1Y", "limit": 40, "sector": ""}` answers `{"count","of","with_figures","scanned_at","items":[{"id","symbol","name","sector","trend","setups","past","close","figures"}]}`.

## 6. Lists, watches, alerts

- `GET /lists`, `POST /lists {"name"}`, `PATCH|DELETE /lists/{n}`, `GET /lists/{n}` (tiles plus `note`, `added_at`, `added_price`, `since_added`, `next`, `news {up,down,flat}`), `POST /follow {"stocks","list","note"}`, `POST /unfollow {"stocks","list"}`, `PATCH /lists/{n}/items/{id} {"note"}`.
- `GET /watches`, `POST /watches {"kind","targets":["all"]|[ids]|["list:1"],"rule":{},"name","every_minutes","loud":0|1|2,"once"}`, `PATCH|DELETE /watches/{id}`, `POST /watches/{id}/run`.
- A `price` rule also gets `on` from the server (the day its level was set): after a split or bonus the level moves with the price. One watch can hold several levels; each rings once per crossing.
- A closing watch that finds the market shut looks again within 15 minutes of the next chance.
```json
{"id": 1, "name": "Trend turns on anything I follow", "kind": "trend", "kind_name": "Trend turns", "targets": ["all"], "target_names": ["Everything I follow"], "rule": {"to": ["down"], "early": true}, "every_minutes": 15, "hours": "market", "loud": 2, "once": false, "on": true, "last_at": null, "next_at": "2026-12-23T21:55:39Z", "last_note": "", "fired": 0, "created_by": "Tradeloft"}
```
Kinds and their rules (from `/guide`):
```json
{"trend": {"name": "Trend turns", "about": "An uptrend weakens or becomes a downtrend, or the other way round", "rule": {"to": ["down", "weakening", "up", "recovering"], "early": true}, "every": 15, "hours": "market"}, "price": {"name": "Price crosses a level", "about": "Above or below a price you set", "rule": {"op": "below", "value": null}, "every": 1, "hours": "market"}, "move": {"name": "Moves a lot in a day", "about": "Up or down by at least this many percent", "rule": {"pct": 4}, "every": 5, "hours": "market"}, "odd_move": {"name": "Moves more than is normal for it", "about": "At least twice its usual day, against the market", "rule": {"times": 2.2}, "every": 5, "hours": "market"}, "volume": {"name": "Heavy trading", "about": "Volume well above its 20-day average", "rule": {"times": 3}, "every": 15, "hours": "market"}, "high_low": {"name": "New 52-week high or low", "about": "", "rule": {}, "every": 15, "hours": "market"}, "news": {"name": "News", "about": "A headline names it", "rule": {"events": [], "bad_only": false}, "every": 15, "hours": "always"}, "filing": {"name": "Company filings", "about": "The company tells the exchange something", "rule": {}, "every": 10, "hours": "always"}, "results": {"name": "Results are coming", "about": "A few days before the board meets on results", "rule": {"days": 3}, "every": 360, "hours": "always"}, "driver": {"name": "A commodity or foreign market moves", "about": "And what that usually does here", "rule": {"pct": 4, "days": 5}, "every": 60, "hours": "always"}, "agent": {"name": "An agent looks into it", "about": "Runs your question on a schedule and writes down what it finds", "rule": {"prompt": "", "agent": ""}, "every": 1440, "hours": "always"}}
```
- `GET /alerts?since=<n>&unread=true&limit=60&quiet=false`: `{"alerts": [Alert], "unread": 5, "newest": 7}`. `quiet=true` also lists what only waits for the daily note. `POST /alerts/read {"alerts": [n]}` or `{}` for all. **Phones poll this every 15 minutes** (or every 15 s in Live mode), pass the last `newest` as `since`, and ring only for `level: now`.

## 7. Research

- Pages: `GET /pages?kind=&q=&stock=`, `GET /pages/{id or slug}`, `POST /pages {"title","body","kind":"note|thesis|report","stocks","facts","sources","collection"}`, `PATCH /pages/{ref} {"title","body","stocks","facts","sources","note","status":"kept","base_version"}` (409 when someone changed it meanwhile), `GET /pages/{ref}/versions/{v}`, `DELETE /pages/{id}`.
```json
{"facts": [{"text": "Trades at 36.4 times profit", "url": "", "mark": "checked", "id": "NSE:TEJORA", "metric": "pe", "value": 36.4, "ours": 36.386}], "sources": [{"url": "https://example.com/tejora/annual-report", "title": "Annual report, page 41"}], "versions": [{"version": 1, "by": "Claude", "at": "2026-12-23T21:55:40Z", "note": "First version"}]}
```
  `body` is Markdown. Live blocks stand on their own line: `{{chart HAL 1Y}}`, `{{compare HAL, BEL}}`, `{{horizons HAL}}`, `{{evidence HAL}}`, `{{stock HAL}}`.
- Collections: `GET /collections`, `GET /collections/{ref}` (with `pages`, `comparisons`, `stocks` tiles), `POST /collections {"name","about"}`, `PATCH /collections/{ref}`, `POST /collections/{ref}/items {"kind":"page|comparison|stock","ref"}`, `DELETE /collections/{ref}/items/{kind}/{ref}`.
- Evidence: `GET /ducks/{stock}`, `POST /ducks {"stock","text","side":"for|against","metric","op":">|<","value","by_date","horizon","weight":1-3,"url"}`, `PATCH /ducks/{n} {"status","text","weight","value"}`. With a `metric` Tradeloft measures it itself every day.
- Decisions: `GET /decisions`, `POST /decisions {"stock","call":"buy|wait|skip|hold|sell","reason","horizon","sure":50-99,"wrong_if"}`, `POST /decisions/{n}/lesson {"text"}`.
```json
{"n": 4, "id": "NSE:TEJORA", "symbol": "TEJORA", "name": "Tejora Defence Systems", "at": "2026-12-11T21:55:39Z", "call": "wait", "horizon": "1M", "price": 4905.472, "reason": "Good company, dear price. Wait for a dip or the March orders", "wrong_if": "", "sure": 55, "review_on": "2027-01-23", "due": false, "lesson": "", "since_pct": 3.3, "market_pct": 1.9, "by": "Maya"}
```
- Delete: `DELETE /pages|comparisons|collections|ducks|decisions/{id}`. Everything goes to the trash and can be undone.
- `GET /activity`: `{"activity": [{"id", "at", "who", "via", "text", "can_undo", "undone", …}]}`; show it as "<who> <text>". `POST /activity/{id}/undo`.
- `GET /changes?from=&to=&kinds=&actor=&limit=&cursor=`: `{"changes": [{"id", "at", "kind", "object", "title", "actor": {"type", "name", "via"}, "summary"}], "next_cursor": "…|null"}` (see `docs/CHANGES.md`). Portfolio changes record only `"Changed a holding"` / `"Removed a holding"` with the stock name, never quantities, prices paid or amounts. List and search endpoints accept optional `from`, `to` and `by=created|updated`.

## 8. News

`GET /news?about=<id>|followed|portfolio&q=&kind=news|filing&region=&limit=&before=<unix seconds>` (the `at` of the last story shown): `{"news": [Story]}`. Feeds: `GET /feeds`, `POST /feeds {"name","url","region"}`, `PATCH /feeds/{id} {"on"}` (owner).

## 9. Agents

- `GET /tasks?status=open`, `POST /tasks {"prompt","stocks","agent":"claude|codex|"}`, `GET /tasks/{id}`, `POST /tasks/{id}/cancel`.
- Runner: `POST /tasks/claim {"worker","agents"}` → `{"task": Task|null}`, `POST /tasks/{id}/beat`, `POST /tasks/{id}/finish {"summary","failed"}`, `POST /tasks/{id}/note {"text"}`, `POST /tasks/{id}/release {"summary"}` (back to the queue, with the reason as a note). The script is at `/runner.py`.
- MCP: `/mcp`, streamable HTTP, `Authorization: Bearer tlk_…`. 60 tools with a full key, 35 with a read key.

## 10. Data sources and status

- `GET /providers`, `PUT /providers/{id}/key {"key"}` (owner; tested before it is stored, encrypted, never shown again), `DELETE /providers/{id}/key`, `PATCH /providers/{id} {"on"}`.
```json
{"id": "nse", "name": "NSE India", "gives": ["Indian prices"], "about": "The exchange's own free data service. Live prices 1 to 3 min", "url": "https://www.nseindia.in/", "field": null, "free": null, "best": null, "keyless": true, "has_key": false, "hint": "", "on": true, "state": "working", "ok_at": "2026-12-23T21:55:19Z", "error": "", "calls_today": 1310, "ms": 240}
```
- `GET /status`: version, background jobs with their last run and error, the local model that labels headlines, counts, `demo`.

## 11. Live updates

`GET /events` is a server-sent event stream (cookie or Bearer). Each `data:` line is JSON with a `kind`: `prices {ids}`, `market`, `news {n}`, `alert {n, level, title, id}`, `read`, `task {id}`, `page {id}`, `comparison {id}`, `follow {ids}`, `portfolio {ids}`, `picks`, `close {d}`. Fetch what changed; the event never carries the data itself.

## 12. The portfolio

What a person owns, written down by them or their agents. One list of trades; everything else is worked out from it. Shares are sold first in, first out, as Indian brokers count. Splits and bonuses change old quantities by themselves, and dividends count from the day after the purchase. Nothing here reaches a broker.

Coins (`kind` `crypto`) sit beside the shares. Their price comes in dollars, and each trade keeps the currency it was paid in (`INR`, `USDT`, `USDC`, `USD`, `EUR`, `GBP`, `AED`, `SGD`, `AUD`, `CAD`, `CHF`, `JPY`; Tether and USD Coin count as dollars). A coin's sums are in the currency it was paid with, or in the total's when that was several.

`GET /portfolio?part=all|stocks|crypto` (two holdings shown; `total` is in rupees, or in dollars when everything is American; `rate` is rupees for a dollar when both were added up; `beside` is the same money in the stock's own index since the same days, missing when the dates aren't known; `currency` is the money of a holding's sums and `quoted` that of its `quote`: `fx` turns the second into the first, `fx_total` into the total's; `paid` is what was given for a coin, exactly as written down; `has` counts stocks and coins whatever the part, `parts` has the sums of both when both are shown; a coin's day starts at midnight UTC; `facts` are observations, never advice):
```json
{"part": "all", "has": {"stocks": 10, "crypto": 3}, "total": {"currency": "INR", "count": 12, "value": 998250.21, "invested": 923349.86, "gain": 74900.35, "gain_pct": 8.11, "day": 19911.85, "day_pct": 2.04, "booked": 10224.65, "dividends": 5474.0}, "parts": {"stocks": {"currency": "INR", "count": 9, "value": 878250.29, "invested": 780822.23, "gain": 97428.06, "gain_pct": 12.48, "day": 22839.89, "day_pct": 2.67}, "crypto": {"currency": "INR", "count": 3, "value": 119999.92, "invested": 142527.64, "gain": -22527.72, "gain_pct": -15.81, "day": -2928.04, "day_pct": -2.38}}, "holdings": [{"id": "NSE:SUVARNA", "symbol": "SUVARNA", "name": "Suvarna Point Finance", "kind": "stock", "market": "IN", "currency": "INR", "sector": "Financial Services", "unit": "", "groups": ["nifty50", "nifty500"], "quote": {"price": 2927.25, "prev": 2875.0, "change": 52.25, "pct": 1.8173913043478152, "open": 2875.39, "high": 2953.49, "low": 2875.39, "volume": 153749.1739377121, "at": "2026-12-24T17:35:38Z", "age_s": 14, "source": "demo"}, "trend": {"state": "up", "word": "Uptrend", "since": "2026-12-09", "for": 7, "against": 0, "move": null}, "spark": [2947.5512, 2951.2601, 2927.25], "past": {"1W": 3.7, "1M": 16.5}, "quoted": "INR", "fx": 1.0, "fx_total": 1.0, "quantity": 60.0, "average": 2601.5, "invested": 156090.0, "value": 175635.0, "day": 3135.0, "gain": 19545.0, "gain_pct": 12.52, "dividends": 480.0, "since": "2025-04-23", "beside": {"since": "2025-04-23", "yours_pct": 12.5, "market_pct": 11.6, "market": "NIFTY 50"}, "next": {"id": "NSE:SUVARNA", "d": "2026-12-28", "kind": "dividend", "title": "Dividend 14.00 a share", "url": "", "source": "demo"}, "notice": null, "news": {"up": 0, "down": 0, "flat": 2}, "weight": 17.6}, {"id": "DRV:BITCOIN", "symbol": "BTC", "name": "Bitcoin", "kind": "crypto", "market": "WORLD", "currency": "INR", "sector": "", "unit": "", "groups": [], "quote": {"price": 97517.04, "prev": 98200.0, "change": -682.9600000000064, "pct": -0.6954786150712877, "open": 98242.31, "high": 98461.2, "low": 96241.76, "volume": 2648.9977390507484, "at": "2026-12-24T17:35:47Z", "age_s": 5, "source": "demo"}, "trend": {"state": "down", "word": "Downtrend", "since": "2026-11-03", "for": 0, "against": 6, "move": -11.608501812937078}, "spark": [97955.7516, 95392.2972, 97517.04], "past": {"1W": -8.7, "1M": -16.2}, "quoted": "USD", "fx": 90.5, "fx_total": 90.5, "quantity": 0.0086, "average": 12148023.0, "invested": 104473.0, "value": 75897.51, "day": -531.55, "gain": -28575.49, "gain_pct": -27.35, "dividends": 0.0, "since": "2025-11-07", "beside": {"since": "2025-11-07", "yours_pct": -27.4, "market_pct": 19.1, "market": "NIFTY 50"}, "paid": [{"currency": "INR", "amount": 104473.0}], "next": null, "notice": null, "news": {"up": 0, "down": 0, "flat": 0}, "weight": 7.6}], "sectors": [{"name": "Financial Services", "value": 296336.0, "weight": 29.7}, {"name": "Semiconductors", "value": 245729.22, "weight": 24.6}, {"name": "Crypto", "value": 119999.92, "weight": 12.0}], "currencies": [{"currency": "INR", "value": 632521.07, "weight": 63.4}, {"currency": "USD", "value": 245729.22, "weight": 24.6}, {"currency": "crypto", "value": 119999.92, "weight": 12.0}], "rate": 90.5, "facts": [{"kind": "trend", "text": "BTC, NILVAN, OJAVI, MEGHVI and 1 more are in a downtrend: 22% of the money.", "ids": ["DRV:BITCOIN", "NSE:NILVAN", "NSE:OJAVI", "NSE:MEGHVI", "COIN:ETH"]}, {"kind": "results", "text": "KESARBK, QUILLON report within ten days. Prices often jump then, either way.", "ids": ["NSE:KESARBK", "NSE:QUILLON"]}], "sold": [{"id": "NSE:OJAVI", "symbol": "OJAVI", "name": "Ojavi Pharma", "kind": "stock", "currency": "INR", "quantity": 15.0, "gain": 3631.83, "gain_pct": 18.2, "last": "2026-12-04", "all": false}, {"id": "COIN:ETH", "symbol": "ETH", "name": "Ethereum", "kind": "crypto", "currency": "INR", "quantity": 0.04, "gain": 3238.82, "gain_pct": 28.4, "last": "2026-11-26", "all": false}], "when": "today", "session": {"state": "open", "label": "Demo market: invented companies, made-up prices", "next_open": null}}
```
- `GET /portfolio/history?part=`: `{"currency", "market", "points": [[day, worth, paid, the same money in the market], …]}`, one point per trading day since the first purchase (every fifth day beyond two years), the last one with the prices of now.
- `GET /portfolio/trades?stock=<id>`: `{"trades": [Trade]}`, newest first. No `date` means "owned already". `split` turns the shares of that day into today's.
```json
{"n": 16, "id": "COIN:SOL", "symbol": "SOL", "name": "Solana", "kind": "crypto", "currency": "USDT", "side": "buy", "date": "2026-10-09", "written_on": "2026-12-24T17:33:26Z", "quantity": 1.6, "price": 120.375, "total": 192.6, "charges": 0.0, "note": "From the exchange's statement", "by": "Claude", "split": 1}
```
- `POST /portfolio/trades {"stock","side":"buy|sell","quantity","price"|"total","currency","date":"YYYY-MM-DD"|"","charges","note"}` (`total` is the whole sum instead of the price of one; `currency` is needed for a coin and refused when it isn't a stock's own); `PATCH /portfolio/trades/{n}` with the fields that change; `DELETE /portfolio/trades/{n}`. Selling more than was held on that day is refused with a sentence.
- `PUT /portfolio/holdings {"stock","quantity","average_price"|"total","currency","note"}` replaces what is written down about a stock (0 removes it); `DELETE /portfolio/holdings/{id}`. All of it can be undone.
- `POST /portfolio/import {"text"|"file": base64, "save": false, "replace": false}` reads a broker's CSV or Excel file, or lines like `HAL 25 4200`. Without `save` nothing is written down; the answer says how each line was read: `new`, `same`, `differs` (changed only with `replace`) or `problem`.
```json
{"kind": "trades", "rows": [{"text": "TAMRA 25 401", "id": "NSE:TAMRA", "symbol": "TAMRA", "name": "Tamra Copper", "quantity": 25.0, "price": 401.0, "date": null, "side": "buy", "state": "new", "note": "", "currency": "INR"}, {"text": "SUVARNA 65 2400", "id": "NSE:SUVARNA", "symbol": "SUVARNA", "name": "Suvarna Point Finance", "quantity": 65.0, "price": 2400.0, "date": null, "side": "buy", "state": "differs", "note": "Here it is 60 at 2,460.17", "currency": "INR"}, {"text": "NOSUCH 3 10", "id": null, "symbol": "", "name": "", "quantity": 3.0, "price": 10.0, "date": null, "side": "buy", "state": "problem", "note": "No stock, index or commodity is called 'NOSUCH'."}], "new": 2, "differs": 1, "same": 0, "problems": 1, "saved": 0}
```
- `GET /stocks/{id}` has `holding` (one holding with its `trades`, or null) and `GET /today` has `portfolio` (`value`, `day`, `day_pct`, `gain`, `movers`, or null). `GET /news?about=portfolio` is the news on what is owned (`portfolio:stocks` and `portfolio:crypto` for one part). A watch takes `portfolio` as a target. The event is `portfolio {ids}`.
- `GET /coins?q=` finds coins by name or symbol (without words the largest ones) and lists the currencies one can pay with:
```json
{"coins": [{"id": "DRV:BITCOIN", "symbol": "BTC", "name": "Bitcoin", "kind": "crypto", "market": "WORLD", "currency": "USD", "sector": "", "unit": "", "groups": []}, {"id": "COIN:ETH", "symbol": "ETH", "name": "Ethereum", "kind": "crypto", "market": "WORLD", "currency": "USD", "sector": "", "unit": "", "groups": []}], "currencies": [{"code": "INR", "name": "Indian rupees"}, {"code": "USDT", "name": "Tether"}, {"code": "USDC", "name": "USD Coin"}]}
```
- `GET /coins/{id}?currency=INR` is what one costs now, in dollars (`price`) and in that currency (`here`):
```json
{"id": "DRV:BITCOIN", "symbol": "BTC", "name": "Bitcoin", "kind": "crypto", "market": "WORLD", "currency": "USD", "sector": "", "unit": "", "groups": [], "price": 97517.04, "in": "INR", "here": 8825292.1, "at": "2026-12-24T17:35:47Z"}
```
