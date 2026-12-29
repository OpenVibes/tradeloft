<p align="center">
  <img src="brand/icon.svg" width="96" height="96" alt="Tradeloft icon: a yellow duck holding down a bent white strip on a dark green tile">
</p>

<h1 align="center">Tradeloft</h1>

<p align="center">
  <b>Get your ducks in a row.</b><br>
  A self-hosted research desk for stocks: Indian companies first, with the US stocks and commodities that move them. It watches prices, news and trends all day, compares companies side by side from the next day to the next ten years, and hands your AI agents 60 tools to research with.<br>
  Runs in Docker on your own server. No cloud, no telemetry, and it never places an order.
</p>

<p align="center">
  <a href="https://tradeloft.servewell.site/"><b>Website</b></a> ·
  <a href="https://tradeloft.servewell.site/#film"><b>Film</b></a> ·
  <a href="https://github.com/OpenVibes/tradeloft/releases/latest">Download</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#connect-an-agent">Connect an agent</a> ·
  <a href="#where-the-data-comes-from">Data sources</a> ·
  <a href="#how-it-works-things-out">How it works things out</a> ·
  <a href="#security">Security</a>
</p>

<img src="docs/screenshots/stock.webp" alt="A stock's page: six horizons from a day to ten years drawn as one bent strip, with yellow and white ducks marking the reasons that hold it in place, and the odds and ranges under each horizon">

You read about crude in one tab, a results call in another and a chart in a third, and a month later you can't remember why you liked the company. Tradeloft keeps all of it in one place. It tells you what changed since you last looked, shows how strong the evidence is, and keeps the reasons you gave next to what happened afterwards.

The name comes from the lofts where shipbuilders drew hulls: a thin strip of wood, held in place by lead weights called ducks. Here the strip is your view of a stock and the ducks are your reasons. When a reason stops being true, its duck lifts and you hear about it.

## What it does

**Watching**

- **What changed since you last looked.** The first page lists trends that turned, moves bigger than usual with the part the market explains taken out, news and filings on what you follow, and what is due next. It ends with how many of your stocks did nothing.
- **Watches on your schedule.** A trend that turns, a price, an unusual move, heavy volume, news, filings, results, a move in oil or copper, or a question for an agent: every minute, every six hours or every week, whether the page is open or not.
- **Uptrend to downtrend, dated.** Seven checks vote; five of seven for two days turn it. On NIFTY 500 stocks from 2020 to 2026 it noticed a new downtrend about 24 trading days after the top, with 0.85 false alarms per stock and year. An earlier, less reliable sign is shown apart.
- **Two notes a day.** One before the Indian market opens, one after it closes.

**Owning**

- **Your portfolio.** Write down what you own by hand, from your broker's CSV or Excel file, or by telling an agent. It adds up worth, gain, dividends and what you sold, and draws it beside the same money in NIFTY on the same days. Splits and bonuses are taken into account.
- **Crypto, apart from the shares.** Write down how much of a coin you got, what you paid for all of it, and in which currency: rupees, Tether, dollars, euros and eight others. Coins are priced around the clock and told in the money you paid with. Look at everything, only stocks or only crypto.
- **What stands out.** One stock that is most of the money, holdings in a downtrend, results next week, a reason you wrote that is no longer true. Observations, not advice.
- **Followed by itself.** Whatever you own gets the same alerts, news and daily notes as your watchlist. It stays on your server, and Tradeloft can't place an order.

**Judging**

- **Six horizons on one page.** A day, a week, a month and a year as odds with a range; 5 and 10 years as arithmetic on profit, growth, price and dividends, with two sliders to bend it yourself.
- **Two to eight stocks side by side.** The same horizons, 17 figures, total return from the same day, where three years of return came from, how much they move together, and your own questions with an answer for each. It says "too close to call" when it is.
- **Ripples from abroad.** Oil, metals, New York and Shanghai against Indian sectors: only links that held up in a test of 1,161 pairs, and a list of popular beliefs that didn't.
- **Picks, with the case against.** Hard gates first, then a score, at most three and never two from one sector. "Nothing qualifies today" is a normal answer. Stocks NSE has under surveillance never get in. The next day each card says whether its plan still holds. Every pick is written down with its price and NIFTY's, and the record can't be edited.
- **A trade worked out.** Entry, stop, target and size for the loss you choose, Indian delivery charges included, and 4,000 replays of the stock's own last year.

**Remembering**

- **Research pages with live blocks.** Write `{{chart HAL 1Y}}`, `{{compare HAL, BEL}}` or `{{horizons HAL}}` in Markdown and the page stays current.
- **Numbers that are checked.** Each figure an agent states is marked as matching Tradeloft's own, backed by a source, different, or backed by nothing.
- **Decisions.** What you decided, why, how sure you were, what would prove you wrong, and what the price and the market did since.
- **Drafts, versions, undo.** What an agent writes stays a draft until you keep it. Every change is logged with who made it and can be taken back.

| | |
|---|---|
| <img src="docs/screenshots/today.webp" alt="Today: 21 things changed since yesterday, with unusual moves explained and a list of what needs your eyes"> | <img src="docs/screenshots/compare.webp" alt="Three companies compared over six horizons with an agent's conclusion on top"> |
| What changed since you last looked | An agent's comparison, waiting to be kept |
| <img src="docs/screenshots/market.webp" alt="Bands from oil, metals and US indices on the left to Indian sectors on the right"> | <img src="docs/screenshots/picks.webp" alt="Stocks that stand out, each with reasons for and against and a funnel of how 98 became a few"> |
| Ripples: what moved abroad, and whom that usually moves here | Picks, each with the case against it |
| <img src="docs/screenshots/portfolio.webp" alt="A portfolio of invented companies and three coins beside the same money in NIFTY 50, with what stands out"> | <img src="docs/screenshots/stock.webp" alt="A stock's six horizons as a curve held in place by its reasons"> |
| What you own, beside the same money in the index | Six horizons, held in place by your reasons |
| <img src="docs/screenshots/crypto.webp" alt="Only the coins of the portfolio, with made-up prices"> | <img src="docs/screenshots/watchlist.webp" alt="A watchlist of invented companies"> |
| Crypto by itself, in the currency it was paid with | The watchlist |

Settings has four sets of colours (Loft, White, Black, or like your device) and a **simple look** that leaves only the figures. Each device keeps its own.

<img src="docs/screenshots/colours.webp" alt="The portfolio in white, and a stock's page in black with the simple look">

<sub>Every picture shows the built-in demo: invented companies, prices and news.</sub>

## On your phone

The web app fits a phone's screen, and there is an Android app (10 or newer) in `android/`. It rings when a trend you follow turns or a price you set is reached, and keeps the last copy of what you read for when there is no connection. It asks your own server every 15 minutes, or every 15 seconds with **Live alerts** on; no outside push service is involved. Headlines and filings wait for the daily note and never ring.

| | | | |
|---|---|---|---|
| <img src="docs/screenshots/app-today.webp" alt="Android app, Today: what you own and what needs your eyes"> | <img src="docs/screenshots/app-portfolio.webp" alt="Android app, a portfolio beside the same money in NIFTY 50"> | <img src="docs/screenshots/app-stock.webp" alt="Android app, a stock with the reason for today's move and how much of it is owned"> | <img src="docs/screenshots/app-picks.webp" alt="Android app, a pick with reasons, the case against and a plan"> |
| <img src="docs/screenshots/app-compare.webp" alt="Android app, two stocks over six horizons and who is clearly ahead"> | <img src="docs/screenshots/app-white.webp" alt="Android app, the portfolio in white"> | <img src="docs/screenshots/app-simple.webp" alt="Android app, the watchlist in black with the simple look"> | <img src="docs/screenshots/app-crypto.webp" alt="Android app, only the coins, each with what was paid for it and in which currency"> |

Get [`Tradeloft-android.apk`](https://github.com/OpenVibes/tradeloft/releases/latest/download/Tradeloft-android.apk) from the latest release. To build it yourself: `android/build.sh debug`, or `release` with a signing key made by `android/make-key.sh`.

## Quick start

You need Docker with Compose v2 on a machine you own. [Ollama](https://ollama.com) on the same machine is optional: with it, a local model labels headlines as good or bad news. It never does research: questions go to Claude or Codex.

```bash
git clone https://github.com/OpenVibes/tradeloft
cd tradeloft/server
docker compose up -d --build
```

Open `http://<server>:8720/app/` and create the first account. It owns the server, and sign-up closes after it.

The first start downloads the list of Indian and US stocks and ten years of prices for what you follow. Reading all 500 stocks for Picks takes a few minutes.

To look around first with invented data, you need only Python 3.12 or newer. From the repository's folder:

```bash
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/tradeloft demo
```

It prints the address and a login.

## Connect an agent

Make a key in **Settings → Agents and keys**. Each agent gets its own, so you can see who wrote what. A key can also be read-only.

```bash
claude mcp add --transport http -s user tradeloft http://<server>:8720/mcp --header "Authorization: Bearer tlk_…"
```

Any MCP client that speaks streamable HTTP works the same way.

| Tools | For |
|---|---|
| `overview`, `find_stock`, `stock_brief`, `quotes`, `price_history`, `company_figures` | Finding their way and the numbers |
| `horizons`, `trend_check`, `what_must_be_true`, `explain_move`, `similar_stocks`, `trade_plan` | One stock |
| `compare`, `screen`, `best_now`, `pick_record` | Choosing between stocks |
| `market_pulse`, `outside_forces`, `news`, `upcoming`, `web_search` | The world around it |
| `write_page`, `edit_page`, `save_comparison`, `make_collection`, `collect`, `add_evidence` | Writing research down |
| `portfolio`, `portfolio_trades`, `record_trade`, `set_holding`, `import_holdings`, `edit_trade`, `remove_trade` | What you own |
| `follow`, `make_list`, `add_watch`, `list_alerts`, `record_decision` | Keeping watch |
| `next_task`, `task_note`, `finish_task`, `ask_agent` | Working through your questions |
| `recent_activity`, `changes`, `undo` | What changed and taking things back |

Every list and search (REST and MCP) accepts optional `from`, `to` and `by` (`created` or `updated`) using dates, date-times or words such as `today`, `yesterday` and `last 7 days`. `GET /api/v1/changes` and the MCP `changes` tool return what was created, updated or deleted across pages, collections, comparisons, decisions, evidence, watches, alerts, tasks, holdings and keys, with 30-day tombstones and never any portfolio quantities, prices paid or amounts (see [docs/CHANGES.md](docs/CHANGES.md)).

To ask questions from the app and have an agent on one of your computers answer them, run the small runner there. It takes a question from the queue, starts Claude Code or Codex on it and reports back:

```bash
curl -fsS http://<server>:8720/runner.py -o tradeloft-runner
python3 tradeloft-runner --server http://<server>:8720 --key-file ~/.config/tradeloft/key --agents claude,codex
```

## Where the data comes from

It works without any key. These run from the start:

| Source | Gives | Delay |
|---|---|---|
| NSE's public data service | Indian prices, five years of daily bars | 1 to 3 minutes |
| NSE's published files and feeds | Filings, results dates, dividends, index members, price bands | minutes |
| Yahoo Finance (unofficial) | Long history, US stocks, commodities, company figures | up to 15 minutes |
| 61 newspaper and wire feeds, Google News | Headlines, copies folded into one story | minutes |

Add your own keys in **Settings → Data sources**. Each key is tested, then stored encrypted and never shown again:

| Source | Why add it |
|---|---|
| Upstox | Real-time Indian prices with a free, read-only token |
| Zerodha Kite Connect | Real-time Indian prices, paid |
| Finnhub, Twelve Data, Tiingo, Polygon | Faster US prices, currencies and metals |
| Financial Modeling Prep, Alpha Vantage | More company figures |
| FRED, US Energy Information Administration | US rates and inflation, weekly oil stocks |
| Marketaux | News per stock |
| Tavily, Brave Search, Exa | Web search for your agents |

Prices from free sources can be late or wrong. The time and the source stand next to each price. Check your broker before you trade.

## How it works things out

Tradeloft does the arithmetic. Agents write the words.

- **A day to a year.** Six signals that have been studied for decades: dips of the past week, the past year and half-year without the last month, closeness to the 52-week high, the moving averages, and strength against the market. Their measured link to what came next, on 220 large Indian stocks from 2017 to 2026, was between 0.01 and 0.07, where 1 would be certainty. So the odds never leave 42 to 58 in 100, and "No edge" is the usual answer.
- **Ranges.** The band that held the price about eight times in ten, from the stock's own swings.
- **5 and 10 years.** Reported profit, growth that fades to the economy's, a price-to-profit ratio that drifts to its usual level, dividends and new shares. Three cases, not a forecast. "What it needs" turns the sum around: the growth today's price asks for.
- **Ripples.** Five years of weekly returns with the market's own move taken out, corrected for testing 1,161 pairs at once.

The app says all of this too, under **Settings → How it works things out**. More in [docs/RESEARCH.md](docs/RESEARCH.md).

**This is a research tool, not advice.** It isn't a registered adviser, it doesn't know your situation, and it can't place an order.

## Settings

Put these in `server/.env`. All are optional.

| Variable | Default | What it does |
|---|---|---|
| `TRADELOFT_PORT` | `8720` | Port to listen on |
| `TRADELOFT_BIND` | `0.0.0.0` | Address to listen on |
| `TRADELOFT_TZ` | `UTC` | Time zone for `today`, `yesterday`, time ranges and `changes` (e.g. `Asia/Kolkata`) |
| `TRADELOFT_REGISTRATION` | `closed` | `open` lets more people make accounts |
| `TRADELOFT_UNIVERSE` | `nifty500` | Stocks that Picks and the screener read: `nifty50`, `nifty100`, `nifty200`, `nifty500`, `total` |
| `TRADELOFT_AI` | `on` | `off` never calls Ollama |
| `TRADELOFT_OLLAMA` | `http://127.0.0.1:11434` | Where Ollama is |
| `TRADELOFT_MODEL` | `qwen3.5:9b` | Labels headlines. Smaller models are quicker, but often take bad news for good |

## Security

- Plain HTTP on port 8720. Keep it on a private network such as Tailscale or WireGuard, and firewall it from the internet and your LAN.
- Passwords are hashed with scrypt. Sessions and API keys are stored only as hashes. Data source keys are encrypted with a key that stays in the data volume.
- An API key can't change data sources, passwords or other keys. That takes you, signed in.
- Text from feeds, filings and agents is treated as data: cleaned before it's shown, and never followed as instructions by the local model.
- What leaves your server: requests for prices and news to the sources above, with the names of the stocks you follow in them. Nothing goes to the makers of Tradeloft.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m pytest -q
```

The web app has no build step. The tests run offline on the demo market.

```
tradeloft_server/   server, MCP tools, runner
  sources/          one file per data source
  swing/            Indian delivery rules: setups, costs, trading calendar, replays
  data/             seed lists, feeds, tested links from abroad
  web/app/          the web app (plain ES modules)
  web/landing/      the page every server shows at "/", also the website
server/             Docker files and deploy.sh
site/               deploys that page to Vercel
android/            the phone app (Kotlin, Compose)
CONTRACT.md         the API the apps rely on
```

`server/deploy.sh <ssh-host>` copies the project to a server, builds it, runs the tests in the image and restarts only if they pass. `site/deploy.sh preview` puts the page on a Vercel preview address, and `site/deploy.sh` on https://tradeloft.servewell.site.

## Licence

MIT, see [LICENSE](LICENSE). Bundled: [Lightweight Charts](https://github.com/tradingview/lightweight-charts) by TradingView (Apache 2.0), [marked](https://github.com/markedjs/marked) (MIT), [DOMPurify](https://github.com/cure53/DOMPurify) (Apache 2.0 or MPL 2.0) and the typeface [Anek](https://github.com/EkType/Anek) (OFL).

Not affiliated with NSE, BSE, TradingView, Yahoo or any data provider named here.
