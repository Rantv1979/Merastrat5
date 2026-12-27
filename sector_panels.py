"""V8 Dashboard (01) + Sector Heatmap (03) panels. Paper/research only.

Dashboard is decluttered: Total Advances/Declines, bullish vs bearish
sector summary, trending stocks (with sector), key index levels. The old
junk tile heatmap is gone; sector detail lives in its own tab (03),
tabulated, click/select a sector to drill into its stocks.
Source label is always LIVE / STALE / DEMO (stale is never LIVE).
"""
import html
from datetime import datetime, timezone, timedelta

import nse_data
import sector_heatmap as sh

IST = timezone(timedelta(hours=5, minutes=30))


def _badge(label):
    return {"LIVE": "🟢 LIVE", "STALE": "⚠️ STALE (last good cache)",
            "DEMO": "🟠 DEMO DATA (not live)"}.get(label, label)


def _source_line(st, result, what):
    ts = getattr(result, "fetched_at", None)
    when = ts.strftime("%H:%M:%S IST") if hasattr(ts, "strftime") else "—"
    err = f" · {html.escape(str(result.error))}" if getattr(result, "error", None) else ""
    st.caption(f"{what} · Source: {_badge(result.source_label)} · updated {when} "
               f"· refreshes every 5 min{err}")


def _load(st):
    """(overview_result, stocks, stocks_label) -- movers for trending/drill."""
    ov = nse_data.fetch_market_overview()
    gain = nse_data.fetch_movers("gainers")
    lose = nse_data.fetch_movers("losers")
    if gain.is_demo and lose.is_demo:
        stocks, label = sh.demo_sector_stocks(), "DEMO"
    else:
        stocks = list(gain.data) + list(lose.data)
        label = "STALE" if (gain.stale or lose.stale) else "LIVE"
    return ov, stocks, label


def _pct(v):
    return "—" if v is None else f"{v:+.2f}%"


def render_dashboard_panel(st):
    """01 Dashboard: A/D totals, bullish/bearish sectors, trending stocks,
    key index levels. Nothing else."""
    st.markdown("#### 📊 Dashboard — market breadth & trending stocks")
    ov, stocks, stocks_label = _load(st)
    _source_line(st, ov, "Sectors/indices")
    data = ov.data or {}
    table = sh.sector_table(data.get("sectors") or [], stocks)
    ad = sh.advance_decline_summary(table)
    breadth = data.get("breadth")
    if breadth and breadth.get("advances") is not None:
        adv, dec, unc = breadth["advances"], breadth["declines"], breadth.get("unchanged") or 0
        basis = f"total market ({breadth.get('from')})"
    else:
        adv, dec, unc = ad["advances"], ad["declines"], ad["unchanged"]
        basis = "sector constituents (overlap between sectors; breadth gauge)"
    ratio = round(adv / dec, 2) if dec else None
    c = st.columns(5)
    c[0].metric("▲ Total Advances", adv)
    c[1].metric("▼ Total Declines", dec)
    c[2].metric("Unchanged", unc)
    c[3].metric("A/D ratio", ratio if ratio is not None else "—")
    c[4].metric("Breadth", f"{adv/(adv+dec)*100:.0f}% adv" if (adv + dec) else "—")
    st.caption(f"Advance/decline basis: {basis}. Verdict: **{ad['verdict']}** "
               f"(from sector A/D).")
    if (adv + dec) > 0:
        adv_w = adv / (adv + dec) * 100
        st.markdown(
            f"<div style='display:flex;height:16px;border-radius:8px;overflow:hidden;"
            f"border:1px solid #dde3ec;margin:4px 0 10px'>"
            f"<div style='width:{adv_w:.1f}%;background:#16a34a'></div>"
            f"<div style='flex:1;background:#dc2626'></div></div>",
            unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    c1.success(f"**Bullish sectors ({len(ad['bullish_sectors'])}):** "
               + (", ".join(ad["bullish_sectors"]) or "none"))
    c2.error(f"**Bearish sectors ({len(ad['bearish_sectors'])}):** "
             + (", ".join(ad["bearish_sectors"]) or "none"))
    if ad["flat_sectors"]:
        st.caption("Flat sectors: " + ", ".join(ad["flat_sectors"]))

    indices = data.get("indices") or []
    if indices:
        cols = st.columns(len(indices))
        for col, idx in zip(cols, indices):
            col.metric(idx["name"], f"{idx['last']:,.2f}" if idx.get("last") else "—",
                       delta=_pct(idx.get("pct_change")))

    st.markdown("##### 🔥 Trending stocks today (|move| ≥ 2%)")
    st.caption(f"Stock source: {_badge(stocks_label)}. Sector shown for each "
               "stock. Watchlist/triage only -- no entry before 09:30 IST, "
               "confirm opening-range + VWAP (tab 04 Scanner).")
    trend = sh.trending_stocks(stocks)
    if trend:
        st.dataframe([{"Stock": t["symbol"], "Sector": t["sector"],
                       "Move %": round(t["pct_change"], 2), "LTP": t["last"],
                       "Direction": "▲ UP" if t["pct_change"] > 0 else "▼ DOWN"}
                      for t in trend], width="stretch", hide_index=True)
    else:
        st.info("No stock is moving ≥2% right now. That is a valid, common answer.")
    st.caption("Full sector table + drill-down: tab 03 Sector Heatmap. "
               "Signals: tab 02 Signal Board (ACTIVE only when the 7-layer "
               "engine approves on fresh LIVE data).")
    return table


def render_sector_heatmap_panel(st):
    """03 Sector Heatmap: tabulated real sectors only; select a sector to
    see its trending stocks with % day movement."""
    st.markdown("#### 🗺️ Sector Heatmap — tabulated (real sectors only)")
    st.caption("Bond/G-Sec, leveraged, inverse and strategy indices are "
               "excluded by whitelist. Heatmap = triage/breadth, not a buy "
               "signal by itself.")
    ov, stocks, stocks_label = _load(st)
    _source_line(st, ov, "Sector indices")
    st.caption(f"Stock drill-down source: {_badge(stocks_label)}")
    table = sh.sector_table((ov.data or {}).get("sectors") or [], stocks)
    if not table:
        st.warning("No sector data available right now.")
        return None
    st.dataframe([{
        "Sector": r.sector, "% Change": round(r.pct_change, 2) if r.pct_change is not None else None,
        "Advances": r.advances, "Declines": r.declines, "Unchanged": r.unchanged,
        "Breadth % adv": r.breadth_pct, "Trend": r.trend,
        "Top gainer": r.top_gainer or "—", "Top loser": r.top_loser or "—",
    } for r in table], width="stretch", hide_index=True)
    ad = sh.advance_decline_summary(table)
    st.caption(f"Sector A/D totals: ▲ {ad['advances']} / ▼ {ad['declines']} "
               f"(A/D {ad['ad_ratio']}) · Bullish {len(ad['bullish_sectors'])} "
               f"sectors, bearish {len(ad['bearish_sectors'])} · {ad['verdict']}")

    sectors = [r.sector for r in table]
    def _pick_sector(sec):
        # on_click runs BEFORE widgets instantiate on rerun, so setting
        # the selectbox key here is legal (direct assignment after the
        # selectbox exists raises StreamlitWidgetAlreadyInstantiatedError).
        st.session_state["v8_sector_drill"] = sec
    # Quick-pick buttons (clickable sector shortcut)
    quick = sectors[:8]
    for pinned in ("PSU Banks", "Private Banks", "Banks"):
        if pinned in sectors and pinned not in quick:
            quick = quick[:7] + [pinned]
    cols = st.columns(min(len(quick), 8))
    for i, sec in enumerate(quick):
        cols[i].button(sec, key=f"v8_sec_btn_{sec}",
                       on_click=_pick_sector, args=(sec,))
    if st.session_state.get("v8_sector_drill") not in sectors:
        st.session_state["v8_sector_drill"] = sectors[0]
    chosen = st.selectbox("👉 Select a sector to see its stocks", sectors,
                          key="v8_sector_drill")
    row = next((r for r in table if r.sector == chosen), None)
    st.markdown(f"##### {chosen} — stocks by |% move| today"
                + (f" · sector {_pct(row.pct_change)} · {row.trend} · "
                   f"▲{row.advances} ▼{row.declines}" if row else ""))
    drill = sh.sector_stocks(chosen, stocks)
    st.dataframe([{
        "Stock": d["symbol"], "LTP": d["last"],
        "% Move today": round(d["pct_change"], 2) if d["pct_change"] is not None else None,
        "Volume": d["volume"], "RVOL": d["rvol"],
        "Trending ≥2%": "🔥 YES" if d["trending"] else "",
    } for d in drill], width="stretch", hide_index=True)
    st.caption("Representative constituents; live % shown where the stock is "
               "in today's gainers/losers feed, '—' otherwise. 🔥 = |move| ≥ 2%.")
    return table
