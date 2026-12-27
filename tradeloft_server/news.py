"""News: read the feeds, fold copies of one story together, tie each story to the stocks, sectors and drivers it is about,
and say in plain words what kind of event it is.

First rules (names and fixed phrases, always the same answer), then, when a local model is there, one short reading per
story that touches something you follow. The model only sees the headline and the feed's summary; its reading is labelled."""

from __future__ import annotations

import hashlib
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote, urlsplit

from .db import DB, Invalid, iso, jdump, jload
from .market import DATA, IST, Market
from .sources import keyed
from .sources.net import Net, SourceError, public_host

WORD = re.compile(r"[a-z0-9][a-z0-9&'.-]*")
STOP = set("the a an of to in on for and or as at by with from is are was were be has have will its it this that after over up down says said new amid into vs than more most stock stocks share shares market markets india indian today live updates news ltd limited".split())
EVENTS: list[tuple[str, str, int]] = [        # kind, phrase, usual lean
    ("results", r"\bq[1-4]\b|quarterly results|net profit|earnings|profit (?:rises|falls|jumps|drops|surges|declines|after tax)|revenue (?:rises|falls|grows)|results? (?:today|preview|review)|financial results", 0),
    ("order", r"bags? (?:an? )?(?:order|contract)|wins? (?:an? )?(?:order|contract|deal)|order (?:win|book|worth)|awarded|letter of (?:award|intent)", 1),
    ("rating", r"upgrad|downgrad|target price|price target|initiates? coverage|brokerage|overweight|underweight|buy rating|sell rating", 0),
    ("regulator", r"show[- ]cause|penalt|probe|\braids?\b|enforcement directorate|\bcbi\b|tax demand|warning letter|import alert|bars? .* from", -1),
    ("regulator", r"\bsebi\b|tribunal|\bnclt\b|\busfda\b", 0),
    ("deal", r"acqui(?:re|res|sition)|merger|demerger|stake (?:sale|buy)|buyout|takeover|joint venture|block deal|bulk deal", 0),
    ("money", r"\bqip\b|rights issue|raises? (?:rs|₹|\$)|fund ?rais|preferential|bonus issue|buyback|stock split|dividend", 0),
    ("people", r"resign|appoint|steps down|new (?:ceo|cfo|chairman|md)|quits", 0),
    ("pledge", r"pledge|promoter (?:sells|buys|stake|holding)", 0),
    ("rates", r"\brbi\b|repo rate|interest rate|inflation|\bcpi\b|\bfed\b|rate (?:cut|hike)|bond yield|\bgdp\b", 0),
    ("trade", r"tariff|sanction|export (?:ban|duty|curb)|import duty|opec|output cut|windfall tax", 0),
    ("trouble", r"fire at|accident|strike|shutdown|recall|default|fraud|insolvency|plunge|crash", -1)]
RULES = [(k, re.compile(p, re.I), lean) for k, p, lean in EVENTS]
UP = re.compile(r"\b(surg\w+|jump\w*|soar\w*|rall(?:y|ies|ied)|gain(?:s|ed)?|record high|beats?|upgrade[sd]?|uptick|wins?|bags?|rises?|rose|strong|approval|initiates? 'buy')\b", re.I)
DOWN = re.compile(r"\b(falls?|fell|drop(?:s|ped)?|slump\w*|plung\w+|sinks?|crash\w*|miss(?:es|ed)?|downgrade[sd]?|cuts?|weak\w*|loss(?:es)?|probe|penalt\w+|bans?|banned|declin\w+|tumbl\w+)\b", re.I)
DRIVER_WORDS = {"DRV:BRENT": r"\bcrude\b|\bbrent\b|oil price|\bopec\b", "DRV:GOLD": r"\bgold\b(?! ?loan)", "DRV:SILVER": r"\bsilver\b", "DRV:COPPER": r"\bcopper\b", "DRV:ALUMINIUM": r"alumin(?:i)?um",
                "DRV:IRONORE": r"iron ore", "DRV:NATGAS": r"natural gas|\blng\b", "DRV:PALMOIL": r"palm oil|edible oil", "DRV:SUGAR": r"\bsugar\b", "DRV:COTTON": r"\bcotton\b", "DRV:STEEL": r"\bsteel (?:price|demand|import)",
                "DRV:USDINR": r"\brupee\b", "DRV:DXY": r"dollar index", "DRV:US10Y": r"treasury yield|us yields|10-year yield", "IDX:SOX": r"semiconductor|chipmaker|\bchips?\b", "IDX:SP500": r"wall street|s&p 500|dow jones", "IDX:NASDAQ": r"\bnasdaq\b",
                "IDX:SHANGHAI": r"\bchina\b|chinese (?:economy|stimulus|demand)", "IDX:NIFTY50": r"\bnifty\b|\bsensex\b|dalal street",
                "DRV:BITCOIN": r"\bbitcoins?\b|\bbtc\b", "COIN:ETH": r"\bethereum\b|\bether\b", "COIN:SOL": r"\bsolana\b", "COIN:XRP": r"\bxrp\b", "COIN:DOGE": r"\bdogecoin\b"}
DRIVER_RE = {k: re.compile(v, re.I) for k, v in DRIVER_WORDS.items()}
SECTOR_WORDS = {"Information Technology": r"\bit (?:stocks|sector|services|companies|firms)|tech services", "Financial Services": r"\bbanks?\b|\bnbfcs?\b|lender", "Healthcare": r"pharma|drugmaker|hospital",
                "Automobile and Auto Components": r"automaker|auto (?:sales|stocks|sector)|\bevs?\b|two-wheeler", "Metals & Mining": r"\bmetals?\b|steelmaker|mining", "Realty": r"real estate|realty|housing sales",
                "Fast Moving Consumer Goods": r"\bfmcg\b|consumer staples", "Power": r"power (?:sector|demand|stocks)|renewable|solar", "Oil Gas & Consumable Fuels": r"oil marketing|refin(?:er|ing)|\bomcs?\b",
                "Telecommunication": r"telecom|tariff hike", "Capital Goods": r"defen[cs]e (?:stocks|sector|order)|capital goods"}
SECTOR_RE = {k: re.compile(v, re.I) for k, v in SECTOR_WORDS.items()}
PLAIN = {"india", "indian", "new", "bank", "power", "steel", "oil", "gold", "first", "global", "national", "general", "united", "capital", "finance", "ideal", "future", "prime", "max", "star", "sun", "one", "titan", "trent",
         "bharat", "hindustan", "tata", "reliance", "adani", "bajaj", "mahindra", "jsw", "birla", "godrej", "asian", "motor", "motors", "energy", "infra", "foods", "steel", "life", "home", "house", "gas", "coal", "power grid",
         "visa", "ford", "apple", "target", "gap", "block", "match", "best", "strategy", "nike", "premier",
         # first two words of a longer name that mean something else on their own
         "central bank", "central mine", "state bank", "life insurance", "general insurance", "new india", "aditya birla", "gujarat state", "indian energy", "indian metals", "indian railway", "indian renewable", "south indian"}
# Houses that are quoted about other companies far more often than they are the news themselves
HOUSES = {"NSE:MOTILALOFS", "NSE:NUVAMA", "NSE:JMFINANCIL", "NSE:ANANDRATHI", "NSE:ANGELONE", "NSE:IIFLCAPS", "NSE:EMKAY", "NSE:GEOJITFSL", "NSE:CHOICEIN", "NSE:CRISIL", "NSE:ICRA", "NSE:CARERATING",
          "US:GS", "US:JPM", "US:MS", "US:BAC", "US:C", "US:UBS"}
OPINES = re.compile(r"\b(?:sees?|says?|expects?|picks?|initiates?|targets?|bullish|bearish|neutral|buy|sell|overweight|underweight|upgrades?|downgrades?|recommends?|prefers?|favou?rs?|bets?|betting|forecasts?|ideas?|brokerages?)\b", re.I)
KEEP = {"titan", "trent", "nike", "ford", "apple", "visa"}
ALIASES = {"NSE:RELIANCE": ["reliance industries", "ril"], "NSE:HDFCBANK": ["hdfc bank"], "NSE:ICICIBANK": ["icici bank"], "NSE:SBIN": ["sbi", "state bank of india"], "NSE:TCS": ["tcs", "tata consultancy"], "NSE:INFY": ["infosys"],
           "NSE:LT": ["l&t", "larsen"], "NSE:M&M": ["m&m", "mahindra & mahindra", "mahindra and mahindra"], "NSE:HINDUNILVR": ["hul", "hindustan unilever"], "NSE:HAL": ["hal", "hindustan aeronautics"], "NSE:BEL": ["bel", "bharat electronics"],
           "NSE:BHARTIARTL": ["airtel", "bharti airtel"], "NSE:KOTAKBANK": ["kotak mahindra bank", "kotak bank"], "NSE:AXISBANK": ["axis bank"], "NSE:ITC": ["itc"], "NSE:ONGC": ["ongc"], "NSE:NTPC": ["ntpc"], "NSE:POWERGRID": ["power grid"],
           "NSE:COALINDIA": ["coal india"], "NSE:TATASTEEL": ["tata steel"], "NSE:TATAPOWER": ["tata power"], "NSE:JSWSTEEL": ["jsw steel"], "NSE:HINDALCO": ["hindalco"], "NSE:SUNPHARMA": ["sun pharma"], "NSE:DRREDDY": ["dr reddy"],
           "NSE:MARUTI": ["maruti"], "NSE:BAJFINANCE": ["bajaj finance"], "NSE:BAJAJFINSV": ["bajaj finserv"], "NSE:BAJAJ-AUTO": ["bajaj auto"], "NSE:ASIANPAINT": ["asian paints"], "NSE:INDIGO": ["indigo", "interglobe"], "NSE:ETERNAL": ["eternal", "zomato"],
           "NSE:IOC": ["indian oil", "ioc", "iocl"], "NSE:BPCL": ["bpcl", "bharat petroleum"], "NSE:HINDPETRO": ["hpcl", "hindustan petroleum"], "NSE:HCLTECH": ["hcltech", "hcl tech"], "NSE:TECHM": ["tech mahindra"], "NSE:WIPRO": ["wipro"],
           "NSE:VEDL": ["vedanta"], "NSE:HINDZINC": ["hindustan zinc"], "NSE:SUZLON": ["suzlon"], "NSE:BHEL": ["bhel"], "NSE:GAIL": ["gail"], "NSE:DLF": ["dlf"], "NSE:PFC": ["power finance corporation"], "NSE:RECLTD": ["rec ltd"], "NSE:LTIM": ["ltimindtree"],
           "NSE:LICI": ["lic", "life insurance corporation"], "NSE:GICRE": ["gic re"], "NSE:NIACL": ["new india assurance"], "NSE:IRFC": ["irfc", "indian railway finance"], "NSE:IRCTC": ["irctc"], "NSE:IREDA": ["ireda"], "NSE:IEX": ["iex", "indian energy exchange"],
           "NSE:HUDCO": ["hudco"], "NSE:CONCOR": ["concor", "container corporation"], "NSE:SCI": ["shipping corporation"], "NSE:CENTRALBK": ["central bank of india"], "NSE:BANKINDIA": ["bank of india"],
           "US:GOOGL": ["google", "alphabet"], "US:META": ["meta platforms", "facebook"], "US:NVDA": ["nvidia"], "US:TSM": ["tsmc"], "US:BA": ["boeing"], "US:JPM": ["jpmorgan"], "US:GS": ["goldman sachs"], "US:LLY": ["eli lilly"], "US:F": ["ford motor"], "US:V": ["visa inc"]}


# What news searches return besides news: job adverts, bare tickers, fund pages, picture tags
ROLE = re.compile(r"\b(Engineer|Technician|Operator|Supervisor|Superintendent|Geologist|Expert|Architect|Advisor|Planner|Administrator|Specialist|Manager|Lead|Analyst|Officer|Electrician|Mechanic|Coordinator|Driller|Trainee|Apprentice|Intern|Welder|Accountant|Buyer|Hygiene)\b")
JOB = re.compile(r"^(?:(?:[A-Z0-9(&:/|,.-]\S*|to|and|of|in|for|the)\s+)+at\s+[A-Z][\w&'.-]*(?:\s+[A-Z][\w&'.-]*){0,3}$")
PAGE = re.compile(r"Analyst Insights, Price Targets|Stock Price, (?:News|Quote)|Share Price (?:Today|Live)|(?:Quote|Stock) (?:&|and) History|Historical (?:Prices|Data)|^(?:[A-Z0-9&-]+\.(?:NS|BO)|TAG: .*|(?:\S+ ){1,6}ETF)$")


def junk(title: str) -> bool:
    return bool(PAGE.search(title) or (JOB.match(title) and ROLE.search(title)))


def headline(title: str, source: str) -> str:
    """Without the newspaper's name that search feeds add at the end."""
    return re.sub(rf"\s+[-|–]\s+{re.escape(source)}$", "", title, flags=re.I) if source else title


def clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s or "")))).strip()


def when(s: str | float | None) -> float | None:
    if isinstance(s, (int, float)):
        return float(s) or None
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        return d.timestamp() if d.tzinfo else d.replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError, IndexError):
        pass
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        pass
    for f in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, f).replace(tzinfo=IST).timestamp()
        except ValueError:
            continue
    return None


def parse_feed(text: str) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(text.strip().encode("utf-8"))
    except ET.ParseError:
        try:
            root = ET.fromstring(re.sub(r"&(?!#?\w+;)", "&amp;", text.strip()).encode("utf-8"))
        except ET.ParseError as e:
            raise SourceError("the feed isn't valid XML") from e
    out = []
    for it in root.iter():
        tag = it.tag.rsplit("}", 1)[-1].lower()
        if tag not in ("item", "entry"):
            continue
        f: dict[str, str] = {}
        for c in it:
            k = c.tag.rsplit("}", 1)[-1].lower()
            if k == "link":
                f.setdefault("link", c.get("href") or (c.text or ""))
            elif k not in f and (c.text or "").strip():
                f[k] = c.text or ""
        at = when(f.get("pubdate") or f.get("published") or f.get("updated") or f.get("date"))
        if f.get("title"):
            out.append({"title": clean(f["title"]), "url": (f.get("link") or "").strip(), "at": at, "summary": clean(f.get("description") or f.get("summary"))[:700], "source": clean(f.get("source"))})
    return out


def google_news(net: Net, words: str, days: int = 3) -> list[dict[str, Any]]:
    r = net.get("gnews", f"https://news.google.com/rss/search?q={quote(words)}+when:{days}d&hl=en-IN&gl=IN&ceid=IN:en")
    out = parse_feed(r.text)
    for x in out:
        x["title"] = re.sub(rf"\s+-\s+{re.escape(x['source'])}$", "", x["title"]) if x["source"] else x["title"]
        x["summary"] = ""
    return sorted(out, key=lambda x: -(x["at"] or 0))


class News:
    def __init__(self, db: DB, net: Net, m: Market, ai: Any = None) -> None:
        self.db, self.net, self.m, self.ai = db, net, m, ai
        self._names: tuple[float, re.Pattern[str], dict[str, str]] | None = None
        if not db.val("SELECT 1 FROM feeds LIMIT 1"):
            self.db.many("INSERT OR IGNORE INTO feeds(name,url,region,topics,every_minutes) VALUES(?,?,?,?,?)",
                         [(f["name"], f["url"], f["region"], jdump(f["topics"]), f["every"]) for f in json.loads((DATA / "feeds.json").read_text())])

    # ------------------------------------------------------------ who is it about

    def _index(self) -> tuple[re.Pattern[str], dict[str, str]]:
        """One big pattern of company names. Names that are ordinary words need more context and are left out."""
        if self._names and time.time() - self._names[0] < 3600:
            return self._names[1], self._names[2]
        by: dict[str, str] = {}
        for i, al in ALIASES.items():
            for a in al:
                by[a] = i
        for r in self.db.q("SELECT id,name,norm,symbol,groups,market FROM instruments WHERE kind='stock' ORDER BY groups='[]'"):
            n = re.sub(r"\s+", " ", re.sub(r"\b(limited|ltd|inc|corporation|corp|plc|the|company)\b\.?", " ", r["name"].lower()).replace("(us listing)", "")).strip(" .,&-")
            if len(n) >= 4 and (n not in PLAIN or n in KEEP) and (" " in n or len(n) >= 5):
                by.setdefault(n, r["id"])
            words = n.split()
            if len(words) >= 3 and r["groups"] != "[]" and len(" ".join(words[:2])) >= 9 and " ".join(words[:2]) not in PLAIN and words[1] not in ("of", "and", "&"):
                by.setdefault(" ".join(words[:2]), r["id"])
        pat = re.compile(r"(?<![\w&])(?<!reserve )(" + "|".join(re.escape(k) for k in sorted(by, key=len, reverse=True)) + r")(?![\w])(?! (?:securities|research|mutual funds?|mf|caps)\b)", re.I)
        self._names = (time.time(), pat, by)
        return pat, by

    def about(self, title: str, summary: str = "") -> list[tuple[str, str]]:
        pat, by = self._index()
        text, out = f"{title} . {summary}", {}
        for x in pat.finditer(title):
            out[by[x.group(1).lower()]] = "headline"
        for x in pat.finditer(summary):
            if by[x.group(1).lower()] not in HOUSES:
                out.setdefault(by[x.group(1).lower()], "text")
        firms = [i for i, how in out.items() if how == "headline"]
        for i in HOUSES & set(firms):
            if len(firms) > 1 or OPINES.search(title):
                del out[i]
        for k, p in DRIVER_RE.items():
            if p.search(title):
                out.setdefault(k, "headline")
        for k, p in SECTOR_RE.items():
            if p.search(title):
                out.setdefault("sector:" + k, "headline")
        return list(out.items())[:12] if text else []

    @staticmethod
    def kind_of(title: str, summary: str = "") -> tuple[str, int]:
        for k, p, lean in RULES:
            if p.search(title):
                if lean == 0 and k in ("results", "rating", "deal", "money"):
                    up, down = bool(UP.search(title)), bool(DOWN.search(title))
                    lean = 1 if up and not down else -1 if down and not up else 0
                return k, lean
        up, down = bool(UP.search(title)), bool(DOWN.search(title))
        return "", 1 if up and not down else -1 if down and not up else 0

    @classmethod
    def by_rule(cls, r: dict[str, Any]) -> tuple[str, int]:
        """What a story is and whether it is good or bad, by fixed rules only: this is what research uses, never the local model's label."""
        kind, lean = cls.kind_of(r["title"], r["summary"] or "")
        return kind, 0 if "?" in r["title"] else lean     # a question is neither good nor bad news

    # ------------------------------------------------------------ taking stories in

    @staticmethod
    def words(title: str) -> set[str]:
        return {w.strip(".'-") for w in WORD.findall(title.lower())} - STOP

    def _names_in(self, title: str) -> tuple[set[str], set[str]]:
        """(companies, numbers) a headline names."""
        return ({t for t, how in self.about(title) if how == "headline" and t.startswith(("NSE:", "US:", "BSE:"))},
                {x for x in (y.replace(",", "").rstrip(".") for y in re.findall(r"(?<![A-Za-z\d,.])\d[\d,.]*", title)) if not re.fullmatch(r"20[2-4]\d", x)})     # not Q3, FY27 or a year

    @staticmethod
    def _agree(a: tuple[set[str], set[str]], b: tuple[set[str], set[str]]) -> bool:
        return a[0] == b[0] and (not a[1] or not b[1] or bool(a[1] & b[1]))

    def add(self, x: dict[str, Any], source: str, region: str = "", kind: str = "news", links: list[tuple[str, str]] | None = None) -> int | None:
        """Store one story. Returns its number, or None for a copy or something too old."""
        title, at = clean(x.get("title"))[:300], when(x.get("at")) or time.time()
        title = headline(title, clean(x.get("source")) or source)
        if len(title) < 12 or at < time.time() - 20 * 86400 or (kind == "news" and junk(title)):
            return None
        at = min(at, time.time())
        w = self.words(title)
        key = hashlib.sha1((x.get("url") or "").split("?utm")[0].encode() if kind == "filing" else " ".join(sorted(w)).encode()).hexdigest()
        if self.db.val("SELECT n FROM news WHERE key=?", (key,)):
            return None
        same, mine = None, self._names_in(title)
        if kind == "news":
            for o in self.db.q("SELECT n,title,words,same_as FROM news WHERE at>? AND kind='news' ORDER BY at DESC LIMIT 700", (at - 36 * 3600,)):
                ow = set(o["words"].split())
                if len(w & ow) >= 4 and len(w & ow) / max(1, min(len(w), len(ow))) >= 0.62 and self._agree(mine, self._names_in(o["title"])):
                    same = o["same_as"] or o["n"]
                    break
        ev, lean = self.by_rule({"title": title, "summary": x.get("summary")})
        n = self.db.x("INSERT INTO news(key,kind,title,summary,url,source,region,at,got_at,words,same_as,event,lean,read_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'rules')",
                      (key, kind, title, clean(x.get("summary"))[:700], (x.get("url") or "")[:900], (x.get("source") or source)[:80], region, at, time.time(), " ".join(sorted(w)), same, ev, lean)).lastrowid
        got = dict(self.about(title, x.get("summary") or "")) | dict(links or [])
        self.db.many("INSERT OR IGNORE INTO news_links(n,target,how) VALUES(?,?,?)", [(n, t, h) for t, h in got.items()])
        if same:
            self.db.x("UPDATE news SET copies=copies+1 WHERE n=?", (same,))
        return n

    def read_feed(self, f: dict[str, Any]) -> int:
        n, err, count = 0, "", 0
        try:
            items = parse_feed(self.net.page("rss", f["url"]))
            count = len(items)
            for x in items:
                n += self.add(x | ({"source": ""} if "news.google" not in f["url"] else {}), f["name"], f["region"]) is not None
        except SourceError as e:
            err = str(e)
        self.db.x("UPDATE feeds SET checked_at=?, ok_at=CASE WHEN ?='' THEN ? ELSE ok_at END, error=?, items=CASE WHEN ?='' THEN ? ELSE items END WHERE id=?",
                  (time.time(), err, time.time(), err, err, count, f["id"]))
        return n

    def due_feeds(self) -> list[dict[str, Any]]:
        return self.db.q("SELECT * FROM feeds WHERE on_=1 AND (checked_at IS NULL OR checked_at < ? - every_minutes*60) ORDER BY checked_at IS NOT NULL, checked_at LIMIT 12", (time.time(),))

    def read_about(self, id_: str) -> int:
        """News on one followed stock: Google News, plus Finnhub or Marketaux when there is a key."""
        r, n = self.m.get(id_), 0
        known = id_ in self._index()[1].values() or id_ in DRIVER_RE        # then a story has to name it in the headline
        name = re.sub(r"\b(Limited|Ltd\.?|Inc\.?)\b", "", r["name"]).split(" (")[0].strip()
        jobs: list[Any] = [lambda: google_news(self.net, f'"{name}"' + ("" if r["market"] == "IN" else " crypto" if r["kind"] == "crypto" else " stock"), 3)]
        if r["market"] == "US" and self.m.key("finnhub"):
            jobs.append(lambda: keyed.finnhub_news(self.net, self.m.key("finnhub"), r["symbol"]))
        elif self.m.key("marketaux"):
            jobs.append(lambda: keyed.marketaux(self.net, self.m.key("marketaux"), symbols=r["yahoo"]))
        for j in jobs:
            try:
                for x in j()[:25]:
                    if known and id_ not in dict(self.about(x["title"])):
                        continue
                    n += self.add(x, "Google News", r["market"], links=[(id_, "headline" if known else "search")]) is not None
            except SourceError:
                continue
        self.db.set_meta(f"about:{id_}", time.time())
        return n

    def read_filings(self) -> int:
        """Announcements companies made to NSE, newest first, tied to the stock by its registered name."""
        by = {self._plain(r["name"]): r["id"] for r in self.db.q("SELECT id,name FROM instruments WHERE id LIKE 'NSE:%'")}
        n = 0
        for x in parse_feed(self.m.nse.rss("Online_announcements")):
            i = by.get(self._plain(x["title"]))
            subject = x["summary"].split("|SUBJECT:")[-1].strip() if "|SUBJECT:" in x["summary"] else ""
            body = x["summary"].split("|SUBJECT:")[0].strip()
            if not i or subject.upper().endswith("-XBRL") or re.search(r"loss of (share )?certificate|duplicate|newspaper|copy of news", x["summary"], re.I):
                continue
            title = f"{x['title']}: {subject or body[:120]}"
            if self.add({"title": title, "summary": body, "url": x["url"] or f"{i}{x['at']}", "at": x["at"]}, "NSE filing", "IN", "filing", [(i, "filing")]) is not None:
                n += 1
                if re.search(r"board meeting", title, re.I):
                    self._meeting(i, body, x["url"])
        return n

    @staticmethod
    def _plain(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(limited|ltd)\b\.?", "", s.lower()))

    def _meeting(self, id_: str, text: str, url: str) -> None:
        x = re.search(r"\b(\d{1,2})[- ]([A-Za-z]{3})[a-z]*[- ,]+(\d{4})", text)
        if x:
            try:
                d = datetime.strptime(f"{x[1]} {x[2].title()} {x[3]}", "%d %b %Y").strftime("%Y-%m-%d")
            except ValueError:
                return
            kind = "results" if re.search(r"result", text, re.I) else "meeting"
            self.db.x("INSERT OR IGNORE INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,?,?,?,?,?)",
                      (f"{id_}|{kind}|{d}", id_, d, kind, "Board meets on results" if kind == "results" else "Board meeting", url, "nse", time.time()))

    def read_actions(self) -> int:
        """Ex-dates for dividends, splits and bonuses."""
        by = {self._plain(r["name"]): r["id"] for r in self.db.q("SELECT id,name FROM instruments WHERE id LIKE 'NSE:%'")}
        rows = []
        for x in parse_feed(self.m.nse.rss("Corporate_action")):
            name, _, ex = x["title"].partition(" - Ex-Date:")
            i, p = by.get(self._plain(name)), re.search(r"PURPOSE:([^|]+)", x["summary"])
            try:
                d = datetime.strptime(ex.strip(), "%d-%b-%Y").strftime("%Y-%m-%d")
            except ValueError:
                continue
            if i and p:
                t = p[1].strip().capitalize()
                kind = "dividend" if "ividend" in t else "bonus" if "onus" in t else "split" if "plit" in t else "other"
                rows.append((f"{i}|x{kind}|{d}", i, d, kind, "Ex-date: " + t, x["url"], "nse", time.time()))
        self.db.many("INSERT OR IGNORE INTO events(key,id,d,kind,title,url,source,got_at) VALUES(?,?,?,?,?,?,?,?)", rows)
        return len(rows)

    # ------------------------------------------------------------ reading with the local model

    def read_with_model(self, limit: int = 12) -> int:
        """A short reading of the newest stories that touch something followed."""
        if not self.ai or not self.ai.ready():
            return 0
        for r in self.db.q("SELECT n,title,source FROM news WHERE read_by='rules' AND kind='news' AND (title LIKE '% - '||source OR title LIKE '% at %' OR title LIKE '%ETF')"):
            t = headline(r["title"], r["source"])     # stories stored before these rules
            if junk(t):
                self.db.x("DELETE FROM news WHERE n=?", (r["n"],))
            elif t != r["title"]:
                self.db.x("UPDATE news SET title=? WHERE n=?", (t, r["n"]))
        rows = self.db.q("""SELECT DISTINCT n.* FROM news n JOIN news_links l ON l.n=n.n WHERE n.read_by='rules' AND n.same_as IS NULL AND n.at>?
          AND (l.target IN (SELECT id FROM list_items UNION SELECT id FROM trades WHERE trashed_at IS NULL) OR (l.target LIKE 'DRV:%' AND l.target<>'DRV:BITCOIN') OR (l.target='IDX:NIFTY50' AND n.event<>'')) ORDER BY n.at DESC LIMIT ?""", (time.time() - 2 * 86400, limit))
        done = 0
        for r in rows:
            if not self.read_one(r):
                break
            done += 1
        return done

    def read_one(self, r: dict[str, Any]) -> bool:
        linked = {x["target"]: x["how"] for x in self.db.q("SELECT target,how FROM news_links WHERE n=?", (r["n"],))}
        order = [i for i, _ in sorted(self.about(r["title"], r["summary"]), key=lambda x: x[1] != "headline")]     # who the headline names, in its order
        names, ids = self.m.names(linked), sorted(linked, key=lambda i: (linked[i] == "text", order.index(i) if i in order else 99))
        ids = [i for i in ids if i in names][:4]
        got = self.ai.read_story(r["title"], r["summary"], [names[i]["name"] for i in ids], bool(ids) and ids[0].startswith("DRV:"))
        if got is None:
            return False
        why = "" if self.words(got["why"] or "") <= self.words(r["title"]) else got["why"]
        self.db.x("UPDATE news SET read_by=?, event=COALESCE(NULLIF(?,''),event), lean=?, why=? WHERE n=?", (got["by"], got["event"], got["lean"], why, r["n"]))
        return True

    # ------------------------------------------------------------ giving stories out

    def list(self, targets: list[str] | None = None, query: str = "", kind: str = "", since: float | None = None, limit: int = 40, before: float | None = None, region: str = "", span: Any = None) -> list[dict[str, Any]]:
        sql, args = "SELECT n.* FROM news n WHERE n.same_as IS NULL", []
        if targets is not None:
            if not targets:
                return []
            sql += f" AND n.n IN (SELECT n FROM news_links WHERE target IN ({','.join('?' * len(targets))}))"
            args += targets
        for w in self.words(query) if query else ():
            sql += " AND (n.words LIKE ? OR lower(n.summary) LIKE ?)"
            args += [f"%{w}%", f"%{w}%"]
        for cond, v in (("n.kind=?", kind), ("n.at>?", since), ("n.at<?", before), ("n.region=?", region)):
            if v:
                sql += " AND " + cond
                args.append(v)
        if span:
            more, targs = span.sql("n.at", "n.got_at")
            sql += more
            args += targs
        rows = self.db.q(sql + " ORDER BY n.at DESC LIMIT ?", (*args, max(1, min(200, limit))))
        return self.dress(rows)

    def dress(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        links: dict[int, list[str]] = {}
        if rows:
            for x in self.db.q(f"SELECT n,target FROM news_links WHERE n IN ({','.join('?' * len(rows))})", [r["n"] for r in rows]):
                links.setdefault(x["n"], []).append(x["target"])
        names = self.m.names(t for v in links.values() for t in v if ":" in t and not t.startswith("sector:"))
        return [{"n": r["n"], "title": r["title"], "summary": r["summary"], "url": r["url"], "source": r["source"], "at": iso(r["at"]), "kind": r["kind"], "copies": r["copies"],
                 "event": r["event"], "lean": r["lean"], "why": r["why"], "read_by": r["read_by"], "region": r["region"],
                 "about": [{"id": t, "name": names[t]["name"], "symbol": names[t]["symbol"]} if t in names else {"id": t, "name": t.split(":", 1)[-1], "symbol": ""} for t in links.get(r["n"], [])]} for r in rows]

    def mood(self, id_: str, days: int = 7) -> dict[str, int]:
        c = Counter(self.by_rule(r)[1] for r in self.db.q("SELECT n.title,n.summary FROM news n JOIN news_links l ON l.n=n.n WHERE l.target=? AND n.same_as IS NULL AND n.at>?", (id_, time.time() - days * 86400)))
        return {"up": sum(v for k, v in c.items() if k > 0), "down": sum(v for k, v in c.items() if k < 0), "flat": c.get(0, 0)}

    def add_feed(self, a: Any, name: str, url: str, region: str) -> None:
        """A feed of the user's own, read once before it is kept."""
        host = urlsplit(url.strip()).hostname or ""
        if not url.strip().startswith(("http://", "https://")) or not public_host(host):
            raise Invalid("That address isn't a public web page.")
        try:
            if not parse_feed(self.net.page("rss", url.strip())):
                raise Invalid("There are no stories in that feed.")
        except SourceError as e:
            raise Invalid(f"Couldn't read that feed: {e}") from e
        from . import changes  # noqa: PLC0415
        with self.db.tx():
            cur = self.db.x("INSERT OR IGNORE INTO feeds(name,url,region) VALUES(?,?,?)", (name.strip()[:60] or host, url.strip(), region))
            if cur.rowcount:
                aid = self.db.log(a, "feed.add", host)
                changes.record(self.db, a, "feed.created", f"feed:{cur.lastrowid}", changes.safe_title(host, "News feed"), "Added a news feed", activity_id=aid)

    def feeds(self) -> list[dict[str, Any]]:
        return [{"id": f["id"], "name": f["name"], "url": f["url"], "region": f["region"], "topics": jload(f["topics"], []), "on": bool(f["on_"]), "every_minutes": f["every_minutes"], "checked_at": iso(f["checked_at"]),
                 "ok_at": iso(f["ok_at"]), "error": f["error"], "items": f["items"], "host": urlsplit(f["url"]).hostname} for f in self.db.q("SELECT * FROM feeds ORDER BY region='IN' DESC, name")]
