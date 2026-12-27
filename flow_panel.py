"""Streamlit view for money_flow: robot flow diagram, paper signals, support/resistance, table and depth. Never places orders."""
import datetime as dt
import html
import random
import time

import pandas as pd
import streamlit as st

import flow_signals as fs
import money_flow as mf

REFRESH_S = 3           # one quote() call per refresh (Kite limit is about 1 per second)
INDEX = "NIFTY 50"
LEVELS_TTL_S = 300      # support/resistance are re-read every 5 minutes
LEVELS_PER_POLL = 3     # Kite allows about 3 history calls per second
GREEN, RED, AMBER, GREY = "#2ee59d", "#ff5d73", "#ffc857", "#7d8aa0"
TONE = {"BUYERS": GREEN, "SELLERS": RED, "MIXED": AMBER}
e = html.escape


def _qty(v):
    return f"{v / 1e7:.2f}Cr" if v >= 1e7 else f"{v / 1e5:.2f}L" if v >= 1e5 else f"{v / 1e3:.1f}K" if v >= 1e3 else f"{v:.0f}"


def _text(x, y, s, size=11, fill="#c9d4e5", anchor="start", weight=400):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}" '
            f'font-family="JetBrains Mono,Consolas,monospace">{e(str(s))}</text>')


def _node(x, y, w, h, title, lines, color="#3fd0ff"):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="#101a2b" stroke="{color}" stroke-opacity=".55"/>',
           f'<rect x="{x}" y="{y}" width="{w}" height="21" rx="7" fill="{color}" fill-opacity=".22"/>',
           _text(x + 9, y + 15, title, 11, "#ffffff", weight=700)]
    for i, (label, value) in enumerate(lines):
        yy = y + 37 + i * 16
        out += [_text(x + 9, yy, label, 10, GREY), _text(x + w - 9, yy, value, 10, "#e6edf7", "end")]
    return "".join(out)


def _wire(x1, y1, x2, y2, color, width, now, live):
    mid = (x1 + x2) / 2
    path = f"M{x1},{y1} C{mid},{y1} {mid},{y2} {x2},{y2}"
    anim = f"animation:mfdash 1.2s linear infinite;animation-delay:-{now % 1.2:.2f}s;" if live else ""
    return (f'<path d="{path}" fill="none" stroke="{color}" stroke-opacity=".18" stroke-width="{width + 3:.1f}"/>'
            f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width:.1f}" stroke-dasharray="7 9" style="{anim}"/>')


def _robot(x, y, now):
    """A simple original robot head: the bot 'brain' of the diagram."""
    return (f'<g transform="translate({x},{y})"><line x1="34" y1="0" x2="34" y2="12" stroke="#3fd0ff" stroke-width="3"/>'
            f'<circle class="led" cx="34" cy="0" r="5" fill="#2ee59d"/><rect x="0" y="12" width="68" height="50" rx="14" fill="#101a2b" stroke="#3fd0ff" stroke-width="2"/>'
            f'<circle class="led" cx="21" cy="33" r="7" fill="#3fd0ff"/><circle class="led" cx="47" cy="33" r="7" fill="#3fd0ff"/>'
            f'<path d="M20,50 h28" stroke="#7d8aa0" stroke-width="3" stroke-dasharray="4 3"/></g>')


def flow_svg(rows, scanned, source, live, now, desk, all_levels, net):
    """The robot graph: feed -> volume -> liquidity -> stocks -> buyers/sellers -> levels -> signals, with a run log."""
    stocks = rows[:8]
    liquid = [r for r in rows if r["liquid"]]
    buyers = [r for r in rows if r["state"] == "BUYERS"]
    sellers = [r for r in rows if r["state"] == "SELLERS"]
    buy = sum(r["buy"] * r["ltp"] for r in rows) / 1e7
    sell = sum(r["sell"] * r["ltp"] for r in rows) / 1e7
    peak = max([r["window_cr"] for r in stocks] + [1e-9])
    open_ = desk.open()
    W, H = 1400, 790
    wires, nodes = [], []
    nodes.append(_text(16, 26, "RANTV FLOW BOT", 17, "#ffffff", weight=700))
    nodes.append(_text(182, 26, f"{'SCANNING' if live else 'IDLE'}  |  {source}  |  {dt.datetime.fromtimestamp(now, mf.IST):%H:%M:%S} IST  |  signals open {len(open_)}  |  orders NONE",
                       11, GREEN if live else GREY))
    nodes.append(_robot(55, 120, now))
    nodes.append(_text(89, 204, "BOT BRAIN", 10, GREY, "middle"))
    nodes.append(_node(14, 270, 150, 92, "1 MARKET FEED", [("source", source), ("symbols", scanned), ("every", f"{REFRESH_S}s")]))
    nodes.append(_node(188, 270, 150, 92, "2 VOLUME RANK", [("by", "turnover"), ("kept", len(rows)), ("shown", len(stocks))]))
    nodes.append(_node(362, 270, 150, 92, "3 LIQUIDITY", [("spread max", f"{mf.MAX_SPREAD_BPS:.0f} bps"), ("pass", len(liquid)), ("thin", len(rows) - len(liquid))]))
    wires.append(_wire(89, 184, 89, 270, "#3fd0ff", 2, now, live))
    for x1, x2 in ((164, 188), (338, 362)):
        wires.append(_wire(x1, 316, x2, 316, "#3fd0ff", 2, now, live))
    for i, r in enumerate(stocks):
        y = 46 + i * 68
        color = TONE.get(r["state"], GREY)
        sup, res = fs.nearest(all_levels.get(r["symbol"], {}), r["ltp"])
        wires.append(_wire(512, 316, 556, y + 31, "#3fd0ff", 1.2, now, live))
        nodes.append(_node(556, y, 236, 62, f"{r['symbol'][:13]}  {r['ltp']:,.2f}  {r['chg']:+.2f}%",
                           [(f"{r['state']}  flow {r['imbalance']:+.2f}", f"Rs {r['turnover_cr']:,.0f} Cr"),
                            (f"S {sup[1]:,.1f}" if sup else "S -", f"R {res[1]:,.1f}" if res else "R -")], color))
        width = 1 + 5 * r["window_cr"] / peak
        share = r["buy"] + r["sell"]
        if share:
            if r["buy"] / share > 0.2:
                wires.append(_wire(792, y + 31, 858, 176, GREEN, width * r["buy"] / share, now, live))
            if r["sell"] / share > 0.2:
                wires.append(_wire(792, y + 31, 858, 456, RED, width * r["sell"] / share, now, live))
    nodes.append(_node(858, 130, 150, 92, "4a BUYERS", [("est. value", f"Rs {buy:,.1f} Cr"), ("leading", len(buyers)), ("window", "5 min")], GREEN))
    nodes.append(_node(858, 410, 150, 92, "4b SELLERS", [("est. value", f"Rs {sell:,.1f} Cr"), ("leading", len(sellers)), ("window", "5 min")], RED))
    wires.append(_wire(1008, 176, 1038, 316, GREEN, 2, now, live))
    wires.append(_wire(1008, 456, 1038, 316, RED, 2, now, live))
    nodes.append(_node(1038, 262, 140, 108, "5 SIGNAL ENGINE", [("net flow", f"{net:+.2f}"), ("levels", len(all_levels)), ("hold", f"{desk.hold_s:.0f}s"), ("min R:R", f"1:{fs.MIN_RR}")], AMBER))
    if not open_:
        wires.append(_wire(1178, 316, 1210, 316, GREY, 1.5, now, live))
        nodes.append(_node(1210, 270, 176, 92, "6 SIGNALS", [("open", 0), ("status", "waiting"), ("orders", "NONE")], GREY))
    for i, sig in enumerate(open_[:fs.MAX_OPEN]):
        y = 46 + i * 108
        color = GREEN if sig.side > 0 else RED
        wires.append(_wire(1178, 316, 1210, y + 49, color, 3, now, live))
        nodes.append(_node(1210, y, 176, 98, f"{sig.action} {sig.symbol[:11]}",
                           [("entry", f"{sig.entry:,.2f}"), ("target", f"{sig.target:,.2f}"), ("stop", f"{sig.stop:,.2f}"), ("now", f"{sig.r_now:+.2f}R")], color))
    # bottom panels
    for x, w, title in ((14, 690, "RUN LOG"), (718, 668, "BOT CHECKS (why no signal yet)")):
        nodes.append(f'<rect x="{x}" y="600" width="{w}" height="176" rx="7" fill="#0b1322" stroke="#1d2a40"/>')
        nodes.append(_text(x + 12, 620, title, 11, "#3fd0ff", weight=700))
    events = desk.log[-8:][::-1] or [(now, "bot started, watching flow")]
    for i, (t, msg) in enumerate(events):
        nodes.append(_text(26, 642 + i * 17, f"{dt.datetime.fromtimestamp(t, mf.IST):%H:%M:%S}  {msg}", 10))
    checks = [(k, v) for k, v in desk.why.items() if v and v != "already signalled"][:8]
    for i, (sym, why) in enumerate(checks or [("-", "no stock is in BUYERS or SELLERS state")]):
        nodes.append(_text(730, 642 + i * 17, f"{sym[:14]:<14} {why}", 10))
    scan = f'animation:mfscan 4s linear infinite;animation-delay:-{now % 4:.2f}s;' if live else "display:none;"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
            f'<style>@keyframes mfdash{{to{{stroke-dashoffset:-16}}}}@keyframes mfscan{{from{{transform:translateX(0)}}to{{transform:translateX({W}px)}}}}'
            f'@keyframes mfled{{50%{{opacity:.25}}}}.led{{animation:mfled 1.4s infinite}}</style>'
            f'<defs><pattern id="g" width="28" height="28" patternUnits="userSpaceOnUse"><path d="M28,0H0V28" fill="none" stroke="#14233a" stroke-width="1"/></pattern></defs>'
            f'<rect width="{W}" height="{H}" rx="12" fill="#070d18"/><rect width="{W}" height="{H}" fill="url(#g)"/>'
            f'<rect x="0" y="36" width="2" height="554" fill="#3fd0ff" opacity=".35" style="{scan}"/>'
            f'{"".join(wires)}{"".join(nodes)}</svg>')


def signal_cards(desk, all_levels):
    open_ = desk.open()
    if not open_:
        return ('<div style="padding:14px;border:1px dashed #9aa6b8;border-radius:10px">No open signal. The bot issues one only when '
                'every check passes.</div>')
    cards = []
    for x in open_:
        color = "#0f9d66" if x.side > 0 else "#d6334c"
        sup, res = fs.nearest(all_levels.get(x.symbol, {}), x.ltp)
        cell = lambda k, v: f'<div><div style="font-size:11px;opacity:.65">{k}</div><div style="font:700 15px monospace">{v}</div></div>'
        cards.append(
            f'<div style="border:2px solid {color};border-radius:12px;padding:12px;min-width:250px;flex:1">'
            f'<div style="font:700 18px monospace;color:{color}">{x.action} {e(x.symbol)}</div>'
            f'<div style="font-size:11px;opacity:.65">issued {dt.datetime.fromtimestamp(x.time, mf.IST):%H:%M:%S} IST, paper only</div>'
            f'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:8px">'
            + cell("Entry", f"{x.entry:,.2f}") + cell("Target", f"{x.target:,.2f}") + cell("Stop loss", f"{x.stop:,.2f}")
            + cell("LTP now", f"{x.ltp:,.2f}") + cell("Result", f"{x.r_now:+.2f}R") + cell("Risk : reward", f"1:{x.rr}")
            + cell("Qty", f"{x.qty:,}") + cell("Support", f"{sup[1]:,.2f}" if sup else "-") + cell("Resistance", f"{res[1]:,.2f}" if res else "-")
            + f'</div><div style="font-size:11px;margin-top:6px;opacity:.65">Order value about Rs {x.qty * x.entry:,.0f}</div></div>')
    return '<div style="display:flex;flex-wrap:wrap;gap:10px">' + "".join(cards) + "</div>"


def _ladder(r):
    peak = max([n for _, n in r["bids"] + r["asks"]] + [1])
    def bar(price, qty, color):
        return (f'<div style="display:flex;gap:8px;font:12px monospace;margin:2px 0"><span style="width:80px">{price:,.2f}</span>'
                f'<span style="width:64px;text-align:right">{qty:,.0f}</span><span style="flex:1"><span style="display:block;height:12px;'
                f'width:{qty / peak * 100:.0f}%;background:{color}"></span></span></div>')
    return ("<b>Sell orders waiting</b>" + "".join(bar(p, n, RED) for p, n in reversed(r["asks"]))
            + f'<div style="font:700 14px monospace;margin:6px 0">LTP {r["ltp"]:,.2f} &nbsp; VWAP {r["vwap"]:,.2f}</div>'
            + "".join(bar(p, n, GREEN) for p, n in r["bids"]) + "<b>Buy orders waiting</b>")


def _level(all_levels, r, which):
    found = fs.nearest(all_levels.get(r["symbol"], {}), r["ltp"])[which]
    return round(found[1], 2) if found else None


def _poll(kite, symbols, demo):
    ss = st.session_state
    mode = "demo" if demo else "live"
    if ss.get("mf_key") != (mode, tuple(symbols)):
        ss["mf_key"] = (mode, tuple(symbols))
        ss["mf_book"], ss["mf_t"] = mf.FlowBook(), 0.0
        ss["mf_demo"] = mf.DemoMarket([*symbols, INDEX], seed=None) if demo else None
        ss["mf_desk"], ss["mf_levels"] = fs.SignalDesk(), {}
    now = time.time()
    fresh = now - ss["mf_t"] >= REFRESH_S - 0.5       # other widgets rerun the page; do not poll faster than planned
    if fresh:
        ss["mf_t"] = now
        source = ss["mf_demo"] if demo else kite
        ss["mf_book"].update(source.quote([f"NSE:{s}" for s in [INDEX, *symbols]][:500]), now)
    return ss["mf_book"], now, fresh


def _refresh_levels(kite, book, wanted, demo, now):
    """Read 5-minute candles for the stocks on screen, a few per refresh, and turn them into levels."""
    cache = st.session_state["mf_levels"]          # symbol -> (read at, levels)
    today = dt.datetime.fromtimestamp(now, mf.IST)
    budget = len(wanted) if demo else LEVELS_PER_POLL
    for sym in wanted:
        at, _ = cache.get(sym, (0.0, {}))
        if budget <= 0 or (sym in cache and (demo or now - at < LEVELS_TTL_S)):
            continue
        budget -= 1
        q = book.last[sym][1]
        try:
            if demo:
                candles = fs.demo_candles(q["ltp"], now, random.Random())
            else:
                candles = kite.historical_data(q["token"], today - dt.timedelta(days=7), today, "5minute")
            cache[sym] = (now, fs.levels(candles, now))
        except Exception as exc:                   # keep old levels, try again in a minute
            cache[sym] = (now - LEVELS_TTL_S + 60, cache.get(sym, (0.0, {}))[1])
            st.session_state["mf_desk"].note(now, f"{sym} levels failed: {type(exc).__name__}")
    return {k: v[1] for k, v in cache.items() if v[1]}


def _body(kite, symbols, demo, top_n, hold_s, risk_rs):
    try:
        book, now, fresh = _poll(kite, symbols, demo)
    except Exception as exc:      # expired token, rate limit, network
        st.error(f"Quote request failed: {type(exc).__name__}: {str(exc)[:160]}")
        return
    rows = [r for r in book.top(top_n + 1) if r["symbol"] != INDEX][:top_n]
    if not rows:
        st.warning("No quotes returned yet.")
        return
    is_open = mf.market_is_open()
    desk = st.session_state["mf_desk"]
    desk.hold_s, desk.risk_rs = hold_s, risk_rs
    names = [r["symbol"] for r in rows]
    extra = [x.symbol for x in desk.open() if x.symbol not in names and x.symbol in book.last]
    all_levels = _refresh_levels(kite, book, extra + names, demo, now)
    buy = sum(r["buy"] * r["ltp"] for r in rows)
    sell = sum(r["sell"] * r["ltp"] for r in rows)
    net = (buy - sell) / (buy + sell) if buy + sell else 0.0
    nifty = book.row(INDEX) if INDEX in book.last else None
    hist = book.hist.get(INDEX)
    index_move = (nifty["ltp"] / hist[0][1] - 1) * 100 if nifty and hist else 0.0
    if fresh and (demo or is_open):
        desk.update(rows + [book.row(s) for s in extra], all_levels, net, index_move, now, demo)

    stamp = dt.datetime.fromtimestamp(now, mf.IST).strftime("%H:%M:%S IST")
    if demo:
        st.warning(f"DEMO: random made-up numbers, not market data. Do not trade these signals. {stamp}")
    elif not is_open:
        st.info(f"NSE is closed ({stamp}). No signals. Figures are the last session's.")
    else:
        warm = book.polls * REFRESH_S < mf.WARMUP_S
        st.success(f"LIVE from Kite, {stamp}" + (" (warming up, about 1 minute)" if warm else ""))

    m = st.columns(5)
    done = [x for x in desk.signals if x.status != "OPEN"]
    m[0].metric("Buyers leading", sum(r["state"] == "BUYERS" for r in rows))
    m[1].metric("Sellers leading", sum(r["state"] == "SELLERS" for r in rows))
    m[2].metric("Net flow", f"{net:+.2f}")
    m[3].metric("Nifty 50", f"{nifty['ltp']:,.0f}" if nifty else "-", f"{nifty['chg']:+.2f}%" if nifty else None)
    m[4].metric("Closed signals", len(done), f"{sum(x.r_now for x in done):+.2f}R before charges" if done else None, delta_color="off")
    st.image(flow_svg(rows, len(book.last) - (INDEX in book.last), "DEMO" if demo else "KITE", demo or is_open, now, desk, all_levels, net), width="stretch")
    st.markdown("#### Trade signals (paper)")
    st.html(signal_cards(desk, all_levels))
    if desk.signals:
        log = pd.DataFrame([{"Time": dt.datetime.fromtimestamp(x.time, mf.IST).strftime("%Y-%m-%d %H:%M:%S"), "Stock": x.symbol,
                             "Side": x.action, "Entry": x.entry, "Target": x.target, "SL": x.stop, "Qty": x.qty, "Status": x.status,
                             "Exit": x.exit or None, "R": round(x.r_now, 2)} for x in reversed(desk.signals)])
        st.dataframe(log, hide_index=True, width="stretch")
        st.download_button("Download signals CSV", log.to_csv(index=False), "money_flow_signals.csv", "text/csv", key="mf_csv")
    st.markdown("#### Money flow with support and resistance")
    table = pd.DataFrame([{
        "Stock": r["symbol"], "State": r["state"], "LTP": round(r["ltp"], 2), "Day %": round(r["chg"], 2),
        "Support": _level(all_levels, r, 0), "Resistance": _level(all_levels, r, 1),
        "Turnover ₹Cr": round(r["turnover_cr"], 1), "Volume": _qty(r["volume"]),
        "Buy est. (5m)": _qty(r["buy"]), "Sell est. (5m)": _qty(r["sell"]), "Flow -1..+1": round(r["imbalance"], 2),
        "1m %": round(r["mom"], 2), "vs VWAP %": round(r["vs_vwap"], 2),
        "Spread bps": None if r["spread_bps"] is None else round(r["spread_bps"], 1), "Pending book": round(r["book"], 2),
    } for r in rows])
    st.dataframe(table, hide_index=True, width="stretch")

    pick = st.selectbox("Order book for", [r["symbol"] for r in rows], key="mf_pick")
    r = next((x for x in rows if x["symbol"] == pick), rows[0])
    left, right = st.columns(2)
    left.html(_ladder(r))
    lv = all_levels.get(r["symbol"], {})
    if lv:
        right.dataframe(pd.DataFrame([{"Level": n, "Price": round(v, 2), "Side": "Resistance" if v > r["ltp"] else "Support"}
                                      for n, v in sorted(lv.items(), key=lambda x: -x[1])]), hide_index=True, width="stretch")
    right.metric("Flow (buyers minus sellers)", f"{r['imbalance']:+.2f}", r["state"], delta_color="off")
    right.metric("Spread", "n/a" if r["spread_bps"] is None else f"{r['spread_bps']:.1f} bps")
    right.metric("Value waiting in 5 levels (buy / sell)", f"₹{r['depth_buy'] / 1e5:.1f}L / ₹{r['depth_sell'] / 1e5:.1f}L")


def render(kite, symbols):
    """kite: a connected KiteConnect (or None -> demo only). symbols: NSE tradingsymbols."""
    symbols = [s.removesuffix(".NS") for s in symbols]      # the terminal stores Yahoo-style names
    st.subheader("Money Flow: most traded stocks, buyers vs sellers")
    st.caption("Buy/Sell are ESTIMATES of which side crossed the spread, from quotes polled every few seconds. "
               "Signals are PAPER ideas: no orders are placed, not advice, rules are not backtested.")
    st.caption("For steady 3-second updates run this on its own: streamlit run flow_app.py. Inside the full terminal, its other scans can pause the flow.")
    c1, c2, c3 = st.columns(3)
    run = c1.toggle("Start live flow", key="mf_run")
    demo = c2.toggle("Demo data", value=kite is None, disabled=kite is None, key=f"mf_demo_sw_{kite is None}") or kite is None
    top_n = c3.slider("Stocks in table", 8, 30, 15, key="mf_top")
    c4, c5 = st.columns(2)
    hold = c4.slider("Signal needs BUYERS/SELLERS to hold (minutes)", 1, 10, int(fs.HOLD_S // 60), key="mf_hold") * 60
    risk = c5.number_input("Risk per trade (₹)", 100, 50000, 1000, 100, key="mf_risk")
    if not run:
        st.info("Switch on 'Start live flow'." + (" Connect Kite for real data; without it only demo is available." if kite is None else ""))
        return
    st.fragment(_body, run_every=REFRESH_S)(kite, list(symbols), demo, top_n, hold, float(risk))
