# What Tradeloft is

A research room for stocks that runs on your own server. It follows Indian stocks first, and the American stocks, metals, oil and currencies that move them. It collects prices, filings and news day and night, reads the trend, puts stocks side by side over six horizons, and gives agents 59 tools to research with and a place to put what they find.

It never places orders and never says "buy". It lays out evidence, odds and risks, and keeps score of how good its own calls were.

**Slogan:** Get your ducks in a row.

**The idea behind the look.** In a mould loft, shipbuilders drew the lines of a hull at full size. The curve was a thin wooden strip, a batten, held in place by lead weights called ducks. Your view on a stock is the batten. Each reason for it is a duck. Lift a duck and the curve moves.

## Rules it keeps

1. **Code owns the numbers, agents own the words.** Prices, ratios, odds and ranges are worked out here from stored data. An agent's page states numbers as facts, and each gets a mark: *checked* (matches ours), *cited* (has a link), *differs*, or *unproven*.
2. **Every number has a source and a time.** Old prices look old.
3. **Honest odds.** Over a day or a week almost everything is close to a coin toss, and the screen says "No edge". Five and ten years are arithmetic about growth and price in three cases, never a forecast.
4. **No overall score, no winner by a hair.** The best stock for a horizon is marked only when its lead is bigger than the noise.
5. **"Nothing qualifies" is a normal answer.** So is "no clear reason found".
6. **The case against is as big as the case for.** Every pick carries what would prove it wrong.
7. **Agents' work arrives as a draft.** A person keeps it.
8. **Everything can be undone** and says who did it.

## Screens

**Today.** Only what changed since you last looked: trends that turned, stocks that moved more than usual and why, news and filings that matter, alerts, dates ahead, drafts waiting for you, evidence that slipped, and what moved abroad. It ends with "Nothing else changed in the other N you follow."

**Watchlist.** One tile per stock: price, today, trend state, a line of the last three months, next date, news lean. Sort by move, trend or name. Several lists.

**Portfolio.** What you own: written down by hand, read from a broker's file, or put in by an agent. Coins have a form of their own, which asks how much of the coin, what was paid for all of it, and in which currency; the page shows everything, only stocks, or only crypto. What it is worth and what you paid, the day, dividends, and the same money in NIFTY on the same days. What stands out: one stock that is most of the money, a downtrend, results next week, a reason of yours that is no longer true. The shares, the sectors, what you sold and what that made, and the news on all of it. It is a record. It reaches no broker, and it gives no advice.

**A stock.** The price and why it moved. The chart, with the trend strip under it: every day coloured by the state it was in. The seven checks behind the trend. Six horizons in three groups: *noise* (a day, a week, a month), *trend* (a year), *business* (five and ten years). What must be true for today's price to pay. Figures with their history. The ducks. News. What moves it from outside. Pages about it. A plan (entry, stop, size) for Indian stocks.

**Compare.** Two to eight stocks as rows, horizons as columns. Below: returns on one chart from the same day, figures, where three years of return came from (growth, dividends, a higher price for the same profit), how much they move together, and a question table filled by you or an agent. Saved comparisons show how each stock did since.

**Market.** The Indian market's own trend, how many stocks rise and fall, sectors ranked, the biggest movers, and *Ripples*: what oil, copper, gold or New York did this week and what that usually does to which Indian group.

**Picks.** "What is the best right now?" for days to weeks, or for a year. Gates first, then at most three names, each with reasons, the case against, a plan, and a record that is never edited. A screener for your own rules.

**Research.** Pages, comparisons and collections, by you and by agents. Decisions you wrote down, with what happened since.

**Agents.** Ask a question and an agent on your computer works on it while you watch its notes. Watches: trend turns, prices, odd moves, volume, new highs, news, filings, results, drivers, or an agent on a schedule of your choice.

**Settings.** The colours (Loft, White, Black, or like the device) and a simple look with only the figures, kept on each device. Keys for data sources (tested, encrypted, never shown again), news feeds, API keys for agents, account, status.

## How the trend is read

Seven checks each point up, down or neither: price against its 50-day average, the direction of that average, the 20-day average against the 50-day, Supertrend, the last break of the 20-day range, price against its 200-day average, and strength against the market over 50 days. Five of seven, held for two days, turn a trend. Three pointing the other way mark it as weakening or recovering.

On NIFTY 500 stocks from 2020 to 2026 it noticed a new downtrend about 24 trading days after the top, gave a false alarm about once every 14 months per stock, and missed about one fall in eight. An early sign, Supertrend turning, comes after about 14 trading days with 1.5 false alarms a year. Nothing measured was both quick and reliable.

## How the odds are made

Published, long-studied signals only: short-term reversal, twelve-month momentum, closeness to the 52-week high, moving-average trend and strength against the market. Each has a small measured effect. The odds say how often a stock with these signals did better than a typical one, and they stay between 42 and 58 in 100, because that is all the evidence supports.

The long cases use reported profit, a growth rate that fades to the economy's, and a price-to-profit ratio that drifts to its usual level. "What it needs" turns the sum around: the growth that would make today's price pay a fair return.

## The exchange's own warnings

Every trading evening NSE publishes which stocks it has under surveillance: the graded, long-term, short-term and small-company lists, and companies in insolvency. Tradeloft reads that file. Such a stock says so at the top of its page, is never picked, and raises an alert when it's one you follow. If the file ever changes shape, the old flags stay: a file that can't be read clears nobody.

## What happens to a pick

Picks are chosen from closing prices, once a day. The next day each card says what has happened since: it reached its entry, or it's off because it fell to its stop first. The headline counts only the ones that still hold. In the record a pick is *never triggered* when its entry isn't reached within two sessions or it falls to its stop before that; otherwise it ends at its stop, its target or after 15 sessions. A stock stays one pick for as long as it's open, however often it qualifies again.

## Where wrong numbers come from, and what it does about them

- **Splits and bonuses.** A 5-for-1 split isn't an 80% crash. The day is held back until the whole price history is on one scale, saved prices and price levels move with it, and market value, P/E and P/B stay empty while the reported share count is still the old one.
- **The close.** After the market shuts, a price counts as the day's close only when it arrives from the exchange after the end of trading. If the exchange doesn't answer, the day stays open and it tries again until 21:00. The picks and the evening note wait for it.
- **Holidays.** The list for next year ships with the app. A weekday on which nothing traded is noticed and remembered as a holiday.
- **Missing days.** A history with a trading day missing is fetched again that evening.
- **One story, many papers.** Two reports count as one story only when they name the same companies and their numbers agree, so the results of two companies stay two stories.
- **Links it opens.** It reads pages from the public internet only, checks every redirect, and stops at 6 MB.
