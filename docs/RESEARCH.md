# What Tradeloft's numbers rest on

Every rule in Tradeloft was tested before it went in, on daily prices of Indian stocks. This page has the results, including the poor ones. The tests ran in December 2026.

In short: the next day and week are close to a coin toss, trends are recognised about a month late, ranges are the most dependable thing here, and most of the popular "oil up, airlines down" links don't hold.

## A day to a year

Six signals, all known for decades. The test ranks 220 large Indian stocks by a signal every day from 2017 to 2026, then ranks them again by what they returned next. The number is the average correlation between the two rankings: 0 means the signal knew nothing, 1 means it knew everything.

| Signal | Next day | Next week | Next month | Next year |
|---|---|---|---|---|
| Fell over the past week | 0.022 | 0.028 | | |
| Strong past year, last month left out | 0.011 | 0.026 | 0.046 | 0.033 |
| Strong half-year, last month left out | | | 0.027 | 0.053 |
| Close to the 52-week high | 0.011 | 0.016 | 0.026 | |
| Averages of 20, 50 and 200 days point up | | 0.011 | 0.021 | 0.056 |
| Beat the market over three months | | | 0.017 | 0.068 |

Empty cells weren't distinguishable from noise, or pointed the other way, so Tradeloft doesn't use the signal there.

What this means in practice: among the fifth of stocks that a signal liked best, between 50 and 55 in 100 went on to beat the middle stock. That's why the odds in the app never leave 42 to 58 in 100, and why "No edge" is the usual answer.

Two things flatter these numbers. The test uses companies that are large today, so the ones that collapsed on the way are missing. And it ignores costs: buying and selling on a one-day signal would cost more than the signal earns.

## When an uptrend becomes a downtrend

Seven checks on the price and its 20, 50 and 200-day averages each point up, down or neither. Five of seven pointing down, held for two closes, turn an uptrend into a downtrend. A faster check (Supertrend) gives an early sign before that. The settings were chosen on 2014 to 2019 and then judged on 2020 to 2026, on the companies that were in the NIFTY 500 at the time. A real top is a rise of 20% or more followed by a fall of 20% or more.

| 2020 to 2026 | Delay after the top | Tops missed | False alarms per stock a year |
|---|---|---|---|
| **Tradeloft's rule** | 24 trading days | 13% | 0.85 |
| The early sign | 14 trading days | | 1.55 |
| Price breaks its 20-day low | 17 trading days | 3% | 1.26 |
| 50-day average crosses the 200-day | 43 trading days | 41% | 0.26 |

By the time the rule says "downtrend", the typical stock had already fallen 15% from its top.

Would selling on every downtrend have paid? No. For the median stock from 2020 to 2026, holding returned 19.9% a year with a worst fall of 53%; stepping aside in downtrends returned 11.1% a year with a worst fall of 42%. Use the alert as a reason to look again, not as an order.

## Ranges

The band on a stock page should hold the price eight times in ten. Checked on about 23,000 past weeks and months, it held 80% of the time over a week and 80% over a month. Over a year the plain method held only 75% of the time, so Tradeloft draws that band a tenth wider.

A more elaborate volatility model (GARCH) did no better.

## Ripples from abroad

Twenty-seven outside forces (oil, metals, currencies, US yields, New York, Shanghai and so on) against baskets of Indian companies: 1,161 pairs in all, on 261 weeks of returns. India's own market move was taken out first, otherwise everything seems linked to everything. Testing that many pairs at once throws up dozens of flukes, so the results were corrected for it (Benjamini and Hochberg, at 5%).

82 pairs held up. The app shows the 44 that have a sensible reason behind them.

These popular ones did **not** hold:

- a weaker rupee lifts IT services companies (if anything, the other way round)
- a weaker rupee lifts drug exporters
- rising US yields hurt Indian banks
- rising gold hurts jewellers
- dearer oil hurts city gas companies
- higher freight rates lift Indian shipping companies
- dearer cotton hurts textile makers

A link says what a week like that usually did. It isn't a forecast, and links fade: they'll be measured again.

## Five and ten years

There's no test to show here, and that's the point. Nobody has enough independent ten-year periods to prove a ten-year method. So Tradeloft does arithmetic instead:

    return = profit growth × change in what the market pays for a rupee of profit + dividends − new shares

Growth starts from what the company reported and fades towards the economy's. The price-to-profit ratio drifts towards its usual level. You get three cases and two sliders, and the reverse question: how fast would profit have to grow for today's price to earn you 12% a year?

## Picks

A pick has to pass hard gates first: enough trading, no exchange restrictions it knows about, no results due within days, a trend that isn't down. For trades of days to weeks, the plan is then replayed on the stock's own last year, and one that loses money there isn't picked. Neither is one whose setup lost money on the same stock over ten years. The card shows the replays twice: with last year's rise, and with it taken out, because next year may not rise. Every pick and its result stays on the record, and nobody can edit it, the owner included.

There's no record yet when you install it. Give it a few months before you trust it.

## What isn't in, and why

- **Price-forecasting models.** Several open models draw the next candles. We found no solid evidence that they beat the guess "tomorrow's price is today's price" on Indian stocks, so they stay out.
- **Scores out of 100.** They hide what they're made of. You see the reasons instead.
- **Agents grading their own work.** An agent's page or comparison is a draft until a person keeps it, and numbers that don't match Tradeloft's own are marked.

## Published work behind it

- Jegadeesh, N. (1990). Evidence of predictable behavior of security returns. *Journal of Finance* 45(3), 881–898.
- Jegadeesh, N. and Titman, S. (1993). Returns to buying winners and selling losers: implications for stock market efficiency. *Journal of Finance* 48(1), 65–91.
- George, T. J. and Hwang, C.-Y. (2004). The 52-week high and momentum investing. *Journal of Finance* 59(5), 2145–2176.
- Moskowitz, T. J., Ooi, Y. H. and Pedersen, L. H. (2012). Time series momentum. *Journal of Financial Economics* 104(2), 228–250.
- Daniel, K. and Moskowitz, T. J. (2016). Momentum crashes. *Journal of Financial Economics* 122(2), 221–247.
- Welch, I. and Goyal, A. (2008). A comprehensive look at the empirical performance of equity premium prediction. *Review of Financial Studies* 21(4), 1455–1508.
- Campbell, J. Y. and Shiller, R. J. (1988). Stock prices, earnings, and expected dividends. *Journal of Finance* 43(3), 661–676.
- Benjamini, Y. and Hochberg, Y. (1995). Controlling the false discovery rate: a practical and powerful approach to multiple testing. *Journal of the Royal Statistical Society B* 57(1), 289–300.

This is a research tool, not investment advice.
