"""Money-flow scanner logic: most traded stocks, estimated buyer/seller flow, liquidity and momentum.

READ-ONLY and pure: no Streamlit, no order calls. Feed it Kite quote() dicts through FlowBook.update().

WHAT "BUY" AND "SELL" MEAN HERE -- every trade has both a buyer and a seller. What is estimated is who CROSSED THE SPREAD:
the volume added between two polls is counted as buyer-initiated if the last price is at/above the previous best ask, seller-initiated
if at/below the previous best bid, otherwise by price direction, otherwise left unclassified. One poll covers many trades, so this
is an estimate, not tick-by-tick order flow, and it does not identify institutions.
The pending bid/ask quantities are resting orders. They can be cancelled at any time and are shown only as context.
"""
from __future__ import annotations

import collections
import datetime as dt
import math
import random

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
OPEN_T, CLOSE_T = dt.time(9, 15), dt.time(15, 30)

# Starting values, NOT tuned or backtested.
WINDOW_S = 300.0          # rolling flow window
MOM_S = 60.0              # short momentum look-back
MAX_GAP_S = 20.0          # a longer gap between polls is not attributed to either side
WARMUP_S = 60.0
FLOW_EDGE = 0.20          # |buy-sell| / (buy+sell)
MIN_CLASSIFIED = 0.50     # share of window volume that must be classified
MAX_SPREAD_BPS = 8.0
MIN_DEPTH_RS = 500_000.0  # rupees resting within 5 levels, thinner side


def market_is_open(now=None):
    """NSE cash session on weekdays. Exchange holidays are not checked."""
    now = (now or dt.datetime.now(IST)).astimezone(IST)
    return now.weekday() < 5 and OPEN_T <= now.time() < CLOSE_T


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return v if math.isfinite(v) else 0.0


def parse_quote(q):
    """Kite quote dict -> flat dict, or None if there is no price."""
    ltp = _f(q.get("last_price"))
    if ltp <= 0:
        return None
    depth = q.get("depth") or {}
    bids = [(_f(l.get("price")), _f(l.get("quantity"))) for l in depth.get("buy") or []]
    asks = [(_f(l.get("price")), _f(l.get("quantity"))) for l in depth.get("sell") or []]
    bids = [l for l in bids if l[0] > 0 and l[1] > 0]
    asks = [l for l in asks if l[0] > 0 and l[1] > 0]
    return {"ltp": ltp, "volume": _f(q.get("volume")), "vwap": _f(q.get("average_price")),
            "prev_close": _f((q.get("ohlc") or {}).get("close")),
            "pend_buy": _f(q.get("buy_quantity")), "pend_sell": _f(q.get("sell_quantity")),
            "bids": bids, "asks": asks, "token": q.get("instrument_token")}


def classify(ltp, prev):
    """+1 buyer-initiated, -1 seller-initiated, 0 unknown, using the PREVIOUS poll's book and price."""
    bid = prev["bids"][0][0] if prev["bids"] else 0.0
    ask = prev["asks"][0][0] if prev["asks"] else 0.0
    if ask and ltp >= ask:
        return 1
    if bid and ltp <= bid:
        return -1
    return 1 if ltp > prev["ltp"] else -1 if ltp < prev["ltp"] else 0


class FlowBook:
    """Rolling state per symbol. One instance per browser session."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.last = {}                              # symbol -> (t, parsed quote)
        self.hist = collections.defaultdict(collections.deque)   # symbol -> (t, ltp, buy, sell, unknown)
        self.started = {}
        self.day = None
        self.polls = 0

    def update(self, quotes, now):
        day = dt.datetime.fromtimestamp(now, IST).date()
        if day != self.day:
            self.reset()
            self.day = day
        self.polls += 1
        for key, raw in (quotes or {}).items():
            q = parse_quote(raw)
            if q is None:
                continue
            sym = key.split(":", 1)[-1]
            buy = sell = unknown = 0.0
            prior = self.last.get(sym)
            if prior is None or now - prior[0] > WINDOW_S:  # first sight, or everything held is out of date
                self.hist[sym].clear()
                self.started[sym] = now
            elif now - prior[0] <= MAX_GAP_S:
                delta = max(0.0, q["volume"] - prior[1]["volume"])
                side = classify(q["ltp"], prior[1])
                if side > 0:
                    buy = delta
                elif side < 0:
                    sell = delta
                else:
                    unknown = delta
            h = self.hist[sym]
            h.append((now, q["ltp"], buy, sell, unknown))
            while h and now - h[0][0] > WINDOW_S:
                h.popleft()
            self.last[sym] = (now, q)

    def row(self, sym):
        t, q = self.last[sym]
        h = self.hist[sym]
        buy = sum(x[2] for x in h)
        sell = sum(x[3] for x in h)
        unknown = sum(x[4] for x in h)
        traded = buy + sell + unknown
        imb = (buy - sell) / (buy + sell) if buy + sell > 0 else 0.0
        ref = next((x for x in h if t - x[0] <= MOM_S), h[0])
        mom = (q["ltp"] / ref[1] - 1) * 100
        bid = q["bids"][0][0] if q["bids"] else 0.0
        ask = q["asks"][0][0] if q["asks"] else 0.0
        spread = (ask - bid) / ((ask + bid) / 2) * 1e4 if bid and ask and ask >= bid else None
        depth_b = sum(p * n for p, n in q["bids"])
        depth_a = sum(p * n for p, n in q["asks"])
        pend = q["pend_buy"] + q["pend_sell"]
        vwap = q["vwap"] or q["ltp"]
        age = t - self.started[sym]
        liquid = spread is not None and spread <= MAX_SPREAD_BPS and min(depth_a, depth_b) >= MIN_DEPTH_RS
        if age < WARMUP_S:
            state = "WARMING UP"
        elif not traded:
            state = "NO TRADES"
        elif not liquid:
            state = "THIN"
        elif (buy + sell) / traded < MIN_CLASSIFIED:
            state = "MIXED"
        elif imb >= FLOW_EDGE and q["ltp"] > vwap and mom > 0:
            state = "BUYERS"
        elif imb <= -FLOW_EDGE and q["ltp"] < vwap and mom < 0:
            state = "SELLERS"
        else:
            state = "MIXED"
        return {
            "symbol": sym, "ltp": q["ltp"],
            "chg": (q["ltp"] / q["prev_close"] - 1) * 100 if q["prev_close"] else 0.0,
            "volume": q["volume"], "turnover_cr": q["volume"] * vwap / 1e7,
            "buy": buy, "sell": sell, "unknown": unknown, "imbalance": imb,
            "window_cr": traded * q["ltp"] / 1e7, "mom": mom,
            "vwap": vwap, "vs_vwap": (q["ltp"] / vwap - 1) * 100,
            "spread_bps": spread, "depth_buy": depth_b, "depth_sell": depth_a,
            "book": (q["pend_buy"] - q["pend_sell"]) / pend if pend else 0.0,
            "liquid": liquid, "state": state, "age": age,
            "bids": q["bids"], "asks": q["asks"],
        }

    def top(self, n=15):
        """The n symbols with the highest rupee turnover today."""
        rows = [self.row(s) for s in self.last]
        return sorted(rows, key=lambda r: r["turnover_cr"], reverse=True)[:n]


class DemoMarket:
    """Random made-up quotes in Kite's shape, so the screen can be tried without a login. NOT market data."""

    def __init__(self, symbols, seed=None):
        self.rng = random.Random(seed)
        self.s = {}
        for sym in symbols:
            price = self.rng.uniform(24000, 26000) if sym.startswith("NIFTY") else self.rng.uniform(150, 3500)
            self.s[sym] = {"p": price, "open": price, "vol": self.rng.uniform(2e5, 9e6), "bias": self.rng.uniform(-1, 1)}

    def quote(self, keys):
        out, rng = {}, self.rng
        for key in keys:
            s = self.s[key.split(":", 1)[-1]]
            if rng.random() < 0.04:
                s["bias"] = rng.uniform(-1, 1)
            tick = max(0.05, round(s["p"] * 0.0001 / 0.05) * 0.05)
            s["p"] = max(1.0, s["p"] + tick * (rng.gauss(0, 1.2) + s["bias"]))
            s["vol"] += abs(rng.gauss(0, 1)) * rng.uniform(300, 5000)
            p = round(s["p"] / 0.05) * 0.05
            base = 1_500_000 / p
            lvl = lambda side, i, skew: {"price": round(p + side * tick * (i + 0.5), 2),
                                         "quantity": int(base * rng.uniform(0.15, 1.2) * skew) + 1}
            buy = [lvl(-1, i, 1 + 0.4 * s["bias"]) for i in range(5)]
            sell = [lvl(1, i, 1 - 0.4 * s["bias"]) for i in range(5)]
            out[key] = {"last_price": p, "volume": int(s["vol"]), "average_price": (s["open"] + p) / 2,
                        "ohlc": {"close": s["open"]}, "depth": {"buy": buy, "sell": sell},
                        "buy_quantity": sum(l["quantity"] for l in buy) * 20,
                        "sell_quantity": sum(l["quantity"] for l in sell) * 20}
        return out
