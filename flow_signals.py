"""Support / resistance and paper trade signals for the Money Flow screen. Pure logic: no Streamlit, no order calls.

All numbers below are starting values, NOT backtested. A signal is a paper idea to check, not advice.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from money_flow import IST

FIRST_T, LAST_T, EXIT_T = dt.time(9, 30), dt.time(15, 0), dt.time(15, 10)
HOLD_S = 180.0            # BUYERS / SELLERS must persist this long
GRACE_S = 20.0            # a blip to MIXED shorter than this does not restart the hold
MIN_RISK_PCT, MAX_RISK_PCT = 0.25, 0.90
SL_BUFFER_PCT = 0.05      # stop goes this far beyond the level
MIN_RR, MAX_RR = 1.5, 3.0
COOLDOWN_S = 900.0        # per symbol, after a signal closes
MAX_OPEN = 5


def _day(c):
    return c["date"].astimezone(IST).date() if c["date"].tzinfo else c["date"].date()


def levels(candles, now):
    """5-minute candles (Kite shape, oldest first) -> {name: price}: previous-day pivots, opening range, day high/low, swings."""
    today = dt.datetime.fromtimestamp(now, IST).date()
    days = sorted({_day(c) for c in candles})
    out = {}
    prev = [d for d in days if d < today]
    if prev:
        p = [c for c in candles if _day(c) == prev[-1]]
        h, l, c = max(x["high"] for x in p), min(x["low"] for x in p), p[-1]["close"]
        piv = (h + l + c) / 3
        out.update({"Prev High": h, "Prev Low": l, "Pivot": piv, "R1": 2 * piv - l, "S1": 2 * piv - h,
                    "R2": piv + (h - l), "S2": piv - (h - l)})
    t = [c for c in candles if _day(c) == today]
    if t:
        opening = t[:3]
        out["ORB High"], out["ORB Low"] = max(x["high"] for x in opening), min(x["low"] for x in opening)
        done = t[:-1]                                   # the last candle is still forming
        if done:
            out["Day High"], out["Day Low"] = max(x["high"] for x in done), min(x["low"] for x in done)
        for i in range(2, len(done) - 2):               # swing = extreme of 2 candles each side
            win = done[i - 2:i + 3]
            if done[i]["high"] == max(x["high"] for x in win):
                out["Swing High"] = done[i]["high"]     # the latest one wins
            if done[i]["low"] == min(x["low"] for x in win):
                out["Swing Low"] = done[i]["low"]
    return out


def nearest(lv, price):
    """((support name, price) or None, (resistance name, price) or None)."""
    below = [(n, p) for n, p in lv.items() if p < price]
    above = [(n, p) for n, p in lv.items() if p > price]
    return (max(below, key=lambda x: x[1]) if below else None, min(above, key=lambda x: x[1]) if above else None)


def plan(side, price, lv):
    """side +1 buy / -1 sell -> (dict, "") or (None, reason it was rejected)."""
    if not lv:
        return None, "no support/resistance data yet"
    behind = sorted((p for p in lv.values() if (price - p) * side > 0), key=lambda p: abs(price - p))
    ahead = sorted((p for p in lv.values() if (p - price) * side > 0), key=lambda p: abs(price - p))
    stop = None
    for p in behind:
        s = p - side * price * SL_BUFFER_PCT / 100
        if abs(price - s) >= price * MIN_RISK_PCT / 100:
            stop = s
            break
    if stop is None:
        return None, "no level to place the stop behind"
    risk = abs(price - stop)
    if risk > price * MAX_RISK_PCT / 100:
        return None, "stop too far"
    target = price + side * MIN_RR * risk                     # used when nothing is ahead
    if ahead:
        if abs(ahead[0] - price) < MIN_RR * risk:
            return None, "next " + ("resistance" if side > 0 else "support") + " too close"
        target = price + side * min(abs(ahead[0] - price), MAX_RR * risk)
    return {"entry": round(price, 2), "stop": round(stop, 2), "target": round(target, 2),
            "rr": round(abs(target - price) / risk, 2)}, ""


@dataclass
class Signal:
    symbol: str
    side: int
    time: float
    entry: float
    stop: float
    target: float
    rr: float
    qty: int
    status: str = "OPEN"
    exit: float = 0.0
    closed: float = 0.0
    ltp: float = 0.0

    @property
    def action(self):
        return "BUY" if self.side > 0 else "SELL"

    @property
    def r_now(self):
        price = self.ltp if self.status == "OPEN" else self.exit
        risk = abs(self.entry - self.stop)
        return (price - self.entry) * self.side / risk if risk else 0.0


@dataclass
class SignalDesk:
    hold_s: float = HOLD_S
    risk_rs: float = 1000.0
    signals: list = field(default_factory=list)
    since: dict = field(default_factory=dict)       # symbol -> (state, first seen, last seen)
    log: list = field(default_factory=list)         # (time, text), newest last
    why: dict = field(default_factory=dict)         # symbol -> why no signal

    def note(self, now, text):
        self.log.append((now, text))
        del self.log[:-40]

    def open(self):
        return [s for s in self.signals if s.status == "OPEN"]

    def _close(self, s, now, price, status):
        s.status, s.exit, s.closed = status, price, now
        self.note(now, f"{s.symbol} {s.action} closed: {status} ({s.r_now:+.2f}R)")

    def update(self, rows, all_levels, net, index_move, now, demo=False):
        """rows: FlowBook rows for every symbol needed. net: buyer minus seller lean of the top list. index_move: Nifty % over the window."""
        by = {r["symbol"]: r for r in rows}
        clock = dt.datetime.fromtimestamp(now, IST).time()
        for s in self.open():                           # exits first
            r = by.get(s.symbol)
            if not r:
                continue
            s.ltp = r["ltp"]
            if (s.ltp - s.stop) * s.side <= 0:
                self._close(s, now, s.ltp, "STOP")      # booked at the seen price, which can be worse than the stop
            elif (s.ltp - s.target) * s.side >= 0:
                self._close(s, now, s.target, "TARGET")
            elif not demo and clock >= EXIT_T:
                self._close(s, now, s.ltp, "TIME EXIT")
        self.why = {}
        self.since = {k: v for k, v in self.since.items() if k in by}   # a stock that left the list starts its hold again
        for sym, r in by.items():
            state = r["state"]
            if state not in ("BUYERS", "SELLERS"):
                old = self.since.get(sym)
                if old and now - old[2] > GRACE_S:
                    del self.since[sym]
                continue
            old = self.since.get(sym)
            start = old[1] if old and old[0] == state and now - old[2] <= GRACE_S else now
            self.since[sym] = (state, start, now)
            side = 1 if state == "BUYERS" else -1
            held = now - self.since[sym][1]
            why = ""
            if any(s.symbol == sym and (s.status == "OPEN" or now - s.closed < COOLDOWN_S) for s in self.signals):
                why = "already signalled"
            elif not demo and not FIRST_T <= clock < LAST_T:
                why = "outside 9:30-15:00"
            elif held < self.hold_s:
                why = f"holding {held:.0f}/{self.hold_s:.0f}s"
            elif net * side <= 0:
                why = "net flow is against it"
            elif index_move * side < -0.05:
                why = "Nifty is against it"
            elif len(self.open()) >= MAX_OPEN:
                why = f"{MAX_OPEN} signals already open"
            else:
                p, why = plan(side, r["ltp"], all_levels.get(sym))
                if p:
                    qty = int(self.risk_rs / abs(p["entry"] - p["stop"]))
                    if qty < 1:
                        why = "risk amount too small for one share"
                    else:
                        s = Signal(sym, side, now, qty=qty, ltp=r["ltp"], **p)
                        self.signals.append(s)
                        self.note(now, f"NEW {s.action} {sym} @ {s.entry} SL {s.stop} T {s.target}")
            self.why[sym] = why


def demo_candles(price, now, rng):
    """Made-up 5-minute candles for yesterday and today that end at `price`, so demo mode has levels."""
    end = dt.datetime.fromtimestamp(now, IST).replace(second=0, microsecond=0)
    out = []
    for day, count, p in ((end - dt.timedelta(days=1), 75, price * rng.uniform(0.99, 1.01)), (end, 30, price * rng.uniform(0.995, 1.005))):
        for i in range(count):
            o = p
            p = o + (price - o) / (count - i) + rng.gauss(0, price * 0.0012)
            out.append({"date": day - dt.timedelta(minutes=5 * (count - 1 - i)), "open": o, "close": p,
                        "high": max(o, p) * (1 + abs(rng.gauss(0, 0.0007))), "low": min(o, p) * (1 - abs(rng.gauss(0, 0.0007)))})
    return out
