"""Streamlit view for money_flow: animated node graph, buyer/seller table and 5-level depth. Watch only, never places orders."""
import datetime as dt
import html
import time

import pandas as pd
import streamlit as st

import money_flow as mf

REFRESH_S = 3           # one quote() call per refresh (Kite limit is about 1 per second)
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


def flow_svg(rows, scanned, source, live, now):
    """The 'robot' graph: feed -> volume filter -> liquidity -> top stocks -> buyers / sellers -> watch output."""
    stocks = rows[:8]
    liquid = [r for r in rows if r["liquid"]]
    buyers = [r for r in rows if r["state"] == "BUYERS"]
    sellers = [r for r in rows if r["state"] == "SELLERS"]
    buy = sum(r["buy"] * r["ltp"] for r in rows) / 1e7
    sell = sum(r["sell"] * r["ltp"] for r in rows) / 1e7
    peak = max([r["window_cr"] for r in stocks] + [1e-9])
    W, H = 1200, 600
    wires, nodes = [], []
    nodes.append(_node(14, 230, 150, 92, "1 MARKET FEED", [("source", source), ("symbols", scanned), ("every", f"{REFRESH_S}s")]))
    nodes.append(_node(204, 230, 150, 92, "2 VOLUME RANK", [("by", "turnover"), ("kept", len(rows)), ("shown", len(stocks))]))
    nodes.append(_node(394, 230, 150, 92, "3 LIQUIDITY", [("spread max", f"{mf.MAX_SPREAD_BPS:.0f} bps"), ("pass", len(liquid)), ("thin", len(rows) - len(liquid))]))
    for x1, x2 in ((164, 204), (354, 394)):
        wires.append(_wire(x1, 276, x2, 276, "#3fd0ff", 2, now, live))
    for i, r in enumerate(stocks):
        y = 14 + i * 72
        color = TONE.get(r["state"], GREY)
        wires.append(_wire(544, 276, 600, y + 31, "#3fd0ff", 1.2, now, live))
        nodes.append(_node(600, y, 190, 62, f"{r['symbol'][:13]}  {r['chg']:+.2f}%",
                           [(r["state"], f"Rs {r['turnover_cr']:,.0f} Cr"), ("flow / 1m", f"{r['imbalance']:+.2f} / {r['mom']:+.2f}%")], color))
        width = 1 + 5 * r["window_cr"] / peak
        share = r["buy"] + r["sell"]
        if share:
            if r["buy"] / share > 0.2:
                wires.append(_wire(790, y + 31, 866, 150, GREEN, width * r["buy"] / share, now, live))
            if r["sell"] / share > 0.2:
                wires.append(_wire(790, y + 31, 866, 420, RED, width * r["sell"] / share, now, live))
    nodes.append(_node(866, 104, 152, 92, "4a BUYERS", [("est. value", f"Rs {buy:,.1f} Cr"), ("leading", len(buyers)), ("window", "5 min")], GREEN))
    nodes.append(_node(866, 374, 152, 92, "4b SELLERS", [("est. value", f"Rs {sell:,.1f} Cr"), ("leading", len(sellers)), ("window", "5 min")], RED))
    wires.append(_wire(1018, 150, 1048, 276, GREEN, 2, now, live))
    wires.append(_wire(1018, 420, 1048, 276, RED, 2, now, live))
    net = (buy - sell) / (buy + sell) if buy + sell else 0.0
    nodes.append(_node(1048, 230, 140, 108, "5 WATCH OUTPUT", [("net flow", f"{net:+.2f}"), ("buy watch", len(buyers)), ("sell watch", len(sellers)), ("orders", "NONE")], AMBER))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
           f'<style>@keyframes mfdash{{to{{stroke-dashoffset:-16}}}}</style><rect width="{W}" height="{H}" rx="12" fill="#070d18"/>'
           f'{"".join(wires)}{"".join(nodes)}</svg>')
    return svg


def _ladder(r):
    peak = max([n for _, n in r["bids"] + r["asks"]] + [1])
    def bar(price, qty, color):
        return (f'<div style="display:flex;gap:8px;font:12px monospace;margin:2px 0"><span style="width:80px">{price:,.2f}</span>'
                f'<span style="width:64px;text-align:right">{qty:,.0f}</span><span style="flex:1"><span style="display:block;height:12px;'
                f'width:{qty / peak * 100:.0f}%;background:{color}"></span></span></div>')
    return ("<b>Sell orders waiting</b>" + "".join(bar(p, n, RED) for p, n in reversed(r["asks"]))
            + f'<div style="font:700 14px monospace;margin:6px 0">LTP {r["ltp"]:,.2f} &nbsp; VWAP {r["vwap"]:,.2f}</div>'
            + "".join(bar(p, n, GREEN) for p, n in r["bids"]) + "<b>Buy orders waiting</b>")


def _poll(kite, symbols, demo):
    ss = st.session_state
    mode = "demo" if demo else "live"
    if ss.get("mf_key") != (mode, tuple(symbols)):
        ss["mf_key"] = (mode, tuple(symbols))
        ss["mf_book"], ss["mf_demo"], ss["mf_t"] = mf.FlowBook(), mf.DemoMarket(symbols) if demo else None, 0.0
    now = time.time()
    if now - ss["mf_t"] >= REFRESH_S - 0.5:          # other widgets rerun the page; do not poll faster than planned
        ss["mf_t"] = now
        source = ss["mf_demo"] if demo else kite
        ss["mf_book"].update(source.quote([f"NSE:{s}" for s in symbols][:500]), now)
    return ss["mf_book"], now


def _body(kite, symbols, demo, top_n):
    try:
        book, now = _poll(kite, symbols, demo)
    except Exception as exc:      # expired token, rate limit, network
        st.error(f"Quote request failed: {type(exc).__name__}: {str(exc)[:160]}")
        return
    rows = book.top(top_n)
    if not rows:
        st.warning("No quotes returned yet.")
        return
    is_open = mf.market_is_open()
    stamp = dt.datetime.fromtimestamp(now, mf.IST).strftime("%H:%M:%S IST")
    if demo:
        st.warning(f"DEMO: random made-up numbers, not market data. {stamp}")
    elif not is_open:
        st.info(f"NSE is closed ({stamp}). Figures are the last session's; flow and momentum fill only while trading.")
    else:
        warm = book.polls * REFRESH_S < mf.WARMUP_S
        st.success(f"LIVE from Kite, {stamp}" + (" (warming up, about 1 minute)" if warm else ""))
    st.image(flow_svg(rows, len(book.last), "DEMO" if demo else "KITE", demo or is_open, now), width="stretch")

    table = pd.DataFrame([{
        "Stock": r["symbol"], "State": r["state"], "LTP": round(r["ltp"], 2), "Day %": round(r["chg"], 2),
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
    right.metric("Flow (buyers minus sellers)", f"{r['imbalance']:+.2f}", r["state"], delta_color="off")
    right.metric("Spread", "n/a" if r["spread_bps"] is None else f"{r['spread_bps']:.1f} bps")
    right.metric("Value waiting in 5 levels (buy / sell)", f"₹{r['depth_buy'] / 1e5:.1f}L / ₹{r['depth_sell'] / 1e5:.1f}L")


def render(kite, symbols):
    """kite: a connected KiteConnect (or None -> demo only). symbols: NSE tradingsymbols."""
    symbols = [s.removesuffix(".NS") for s in symbols]      # the terminal stores Yahoo-style names
    st.subheader("Money Flow: most traded stocks, buyers vs sellers")
    st.caption("Buy/Sell are ESTIMATES of which side crossed the spread, from quotes polled every few seconds. "
               "Watch list only: no orders, not advice, thresholds are not backtested.")
    st.caption("For steady 3-second updates run this on its own: streamlit run flow_app.py. Inside the full terminal, its other scans can pause the flow.")
    c1, c2, c3 = st.columns(3)
    run = c1.toggle("Start live flow", key="mf_run")
    demo = c2.toggle("Demo data", value=kite is None, disabled=kite is None, key=f"mf_demo_sw_{kite is None}") or kite is None
    top_n = c3.slider("Stocks in table", 8, 30, 15, key="mf_top")
    if not run:
        st.info("Switch on 'Start live flow'." + (" Connect Kite for real data; without it only demo is available." if kite is None else ""))
        return
    st.fragment(_body, run_every=REFRESH_S)(kite, list(symbols), demo, top_n)
