"""Sector heatmap (v8) -- pure logic. Paper/research only.

WHITELIST classification: only real equity sectors pass. Bond/G-Sec,
leveraged, inverse, USD, TR/PR, strategy/factor and broad indices from
NSE allIndices are excluded by NOT being on the list (v7 used a blacklist
that missed them -- Monday's heatmap was full of G-Sec/leveraged junk).
"""
from dataclasses import dataclass

# Normalised NSE index name -> display sector. Exact match only.
SECTOR_WHITELIST = {
    "NIFTY BANK": "Banks",
    "NIFTY PSU BANK": "PSU Banks",
    "NIFTY PRIVATE BANK": "Private Banks",
    "NIFTY FINANCIAL SERVICES": "Financial Services",
    "NIFTY IT": "IT",
    "NIFTY METAL": "Metal",
    "NIFTY AUTO": "Auto",
    "NIFTY PHARMA": "Pharma",
    "NIFTY REALTY": "Realty",
    "NIFTY FMCG": "FMCG",
    "NIFTY ENERGY": "Energy",
    "NIFTY MEDIA": "Media",
    "NIFTY HEALTHCARE": "Healthcare",
    "NIFTY CONSUMER DURABLES": "Consumer Durables",
    "NIFTY CONSUMER SERVICES": "Consumer Services",
    "NIFTY OIL & GAS": "Oil & Gas",
    "NIFTY INFRASTRUCTURE": "Infrastructure",
    "NIFTY CHEMICALS": "Chemicals",
    "NIFTY CEMENT": "Cement",
    "NIFTY INDIA CEMENT": "Cement",
}

# Representative constituents per display sector (drill-down + symbol map).
# Not exhaustive index membership -- labelled as representative in UI.
SECTOR_STOCKS = {
    "Banks": ["HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK",
              "INDUSINDBK", "BANKBARODA", "PNB", "CANBK", "FEDERALBNK"],
    "PSU Banks": ["SBIN", "BANKBARODA", "PNB", "CANBK", "UNIONBANK",
                  "INDIANB", "CENTRALBK", "MAHABANK"],
    "Private Banks": ["HDFCBANK", "ICICIBANK", "KOTAKBANK", "AXISBANK",
                      "INDUSINDBK", "FEDERALBNK", "IDFCFIRSTB", "BANDHANBNK"],
    "Financial Services": ["BAJFINANCE", "BAJAJFINSV", "HDFCLIFE", "SBILIFE",
                           "ICICIPRULI", "SHRIRAMFIN", "CHOLAFIN", "MUTHOOTFIN"],
    "IT": ["TCS", "INFY", "HCLTECH", "TECHM", "WIPRO", "LTIM", "PERSISTENT",
           "COFORGE", "MPHASIS", "OFSS"],
    "Metal": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "COALINDIA",
              "NMDC", "SAIL", "JINDALSTEL", "NATIONALUM", "HINDCOPPER"],
    "Auto": ["MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO",
             "TATAMOTORS", "ASHOKLEY", "TVSMOTOR", "MOTHERSON", "BOSCHLTD"],
    "Pharma": ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "APOLLOHOSP",
               "TORNTPHARM", "LUPIN", "AUROPHARMA", "BIOCON", "ALKEM"],
    "Realty": ["DLF", "GODREJPROP", "OBEROIRLTY", "PRESTIGE", "PHOENIXLTD",
               "BRIGADE", "LODHA", "SOBHA", "MAHLIFE", "SUNTECK"],
    "FMCG": ["HINDUNILVR", "ITC", "NESTLEIND", "BRITANNIA", "TATACONSUM",
             "DABUR", "MARICO", "COLPAL", "GODREJCP", "VBL"],
    "Energy": ["RELIANCE", "NTPC", "ONGC", "POWERGRID", "BPCL", "IOC",
               "GAIL", "COALINDIA", "TATAPOWER", "ADANIGREEN"],
    "Media": ["BHARTIARTL", "ZEEL", "SUNTV", "PVRINOX", "NETWORK18",
              "TV18BRDCST", "NAZARA", "SAREGAMA"],
    "Healthcare": ["APOLLOHOSP", "MAXHEALTH", "FORTIS", "LALPATHLAB",
                   "DRREDDY", "SUNPHARMA", "CIPLA", "DIVISLAB"],
    "Consumer Durables": ["TITAN", "ASIANPAINT", "HAVELLS", "VOLTAS",
                          "BLUESTARCO", "CROMPTON", "DIXON", "KAJARIACER"],
    "Consumer Services": ["TRENT", "DMART", "INDHOTEL", "JUBLFOOD",
                          "DEVYANI", "SAPPHIRE", "PAGEIND", "ABFRL"],
    "Oil & Gas": ["RELIANCE", "ONGC", "BPCL", "IOC", "GAIL", "HINDPETRO",
                  "OIL", "PETRONET", "IGL", "MGL"],
    "Infrastructure": ["LT", "ADANIPORTS", "ULTRACEMCO", "GRASIM", "NTPC",
                       "POWERGRID", "SIEMENS", "ABB", "BEL", "HAL"],
    "Chemicals": ["PIDILITIND", "SRF", "UPL", "PIIND", "TATACHEM",
                  "DEEPAKNTR", "AARTIIND", "GNFC"],
    "Cement": ["ULTRACEMCO", "GRASIM", "SHREECEM", "AMBUJACEM", "ACC",
               "DALBHARAT", "JKCEMENT", "RAMCOCEM"],
}
SYMBOL_SECTOR = {}
for _sec, _syms in SECTOR_STOCKS.items():
    for _s in _syms:
        SYMBOL_SECTOR.setdefault(_s, _sec)


def _normalise(name):
    text = " ".join(str(name or "").strip().upper().split())
    if text.endswith(" INDEX"):
        text = text[:-6].strip()
    return text


def classify_sector(name):
    """Display sector for an NSE index name, or None if not a real sector
    (bond/G-Sec/leveraged/inverse/strategy/broad -> None)."""
    return SECTOR_WHITELIST.get(_normalise(name))


def is_sector(name):
    return classify_sector(name) is not None


def trend_for(pct_change, advances=None, declines=None):
    """BULLISH / BEARISH / FLAT from % change, confirmed by breadth when
    available. A sector up on price but with most stocks down is FLAT
    (one heavyweight carrying it), not bullish."""
    if pct_change is None:
        return "FLAT"
    breadth = None
    if advances is not None and declines is not None and (advances + declines) > 0:
        breadth = advances / (advances + declines)
    if pct_change >= 0.25 and (breadth is None or breadth >= 0.5):
        return "BULLISH"
    if pct_change <= -0.25 and (breadth is None or breadth <= 0.5):
        return "BEARISH"
    return "FLAT"


@dataclass
class SectorTableRow:
    sector: str
    index_name: str
    pct_change: float = None
    last: float = None
    advances: int = None
    declines: int = None
    unchanged: int = None
    breadth_pct: float = None     # advances/(adv+dec)*100
    trend: str = "FLAT"
    top_gainer: str = None        # "SYMBOL +x.xx%"
    top_loser: str = None


def _stock_pct(stock):
    return getattr(stock, "pct_change", None) if not isinstance(stock, dict) \
        else stock.get("pct_change")


def _stock_symbol(stock):
    return getattr(stock, "symbol", None) if not isinstance(stock, dict) \
        else stock.get("symbol")


def sector_table(sector_rows, stocks=None):
    """Whitelisted sector rows -> [SectorTableRow] sorted by % change desc.
    Junk indices in the input are dropped here too (defence in depth).
    stocks: mover/stock rows used for top gainer/loser per sector."""
    by_sector = {}
    for s in stocks or []:
        sec = SYMBOL_SECTOR.get(str(_stock_symbol(s) or "").upper())
        if sec and _stock_pct(s) is not None:
            by_sector.setdefault(sec, []).append(s)
    out, seen = [], set()
    for r in sector_rows or []:
        name = getattr(r, "name", None) if not isinstance(r, dict) else r.get("name")
        sector = classify_sector(name)
        if sector is None or sector in seen:
            continue
        seen.add(sector)
        get = (lambda k: getattr(r, k, None)) if not isinstance(r, dict) \
            else (lambda k: r.get(k))
        adv, dec = get("advances"), get("declines")
        breadth = (adv / (adv + dec) * 100.0
                   if adv is not None and dec is not None and (adv + dec) > 0
                   else None)
        members = by_sector.get(sector, [])
        gainer = max(members, key=_stock_pct) if members else None
        loser = min(members, key=_stock_pct) if members else None
        if gainer is not None and _stock_pct(gainer) <= 0: gainer = None
        if loser is not None and _stock_pct(loser) >= 0: loser = None
        fmt = lambda s: (f"{_stock_symbol(s)} {_stock_pct(s):+.2f}%"
                         if s is not None else None)
        out.append(SectorTableRow(
            sector=sector, index_name=name, pct_change=get("pct_change"),
            last=get("last"), advances=adv, declines=dec,
            unchanged=get("unchanged"),
            breadth_pct=round(breadth, 1) if breadth is not None else None,
            trend=trend_for(get("pct_change"), adv, dec),
            top_gainer=fmt(gainer), top_loser=fmt(loser)))
    return sorted(out, key=lambda r: -(r.pct_change if r.pct_change is not None else -999))


def advance_decline_summary(table_rows):
    """Total advances/declines/unchanged across whitelisted sectors +
    bullish/bearish/flat sector lists. Constituents overlap between
    sectors (e.g. Banks vs PSU Banks) so totals are a breadth gauge,
    not a unique-stock count -- UI must say so."""
    adv = sum(r.advances or 0 for r in table_rows or [])
    dec = sum(r.declines or 0 for r in table_rows or [])
    unc = sum(r.unchanged or 0 for r in table_rows or [])
    bullish = [r.sector for r in table_rows or [] if r.trend == "BULLISH"]
    bearish = [r.sector for r in table_rows or [] if r.trend == "BEARISH"]
    flat = [r.sector for r in table_rows or [] if r.trend == "FLAT"]
    return {
        "advances": adv, "declines": dec, "unchanged": unc,
        "ad_ratio": round(adv / dec, 2) if dec else None,
        "breadth_pct": round(adv / (adv + dec) * 100.0, 1) if (adv + dec) else None,
        "bullish_sectors": bullish, "bearish_sectors": bearish,
        "flat_sectors": flat,
        "verdict": ("BULLISH breadth" if adv > dec * 1.5 else
                    "BEARISH breadth" if dec > adv * 1.5 else "MIXED breadth"),
    }


def sector_stocks(sector, stocks, threshold_pct=2.0):
    """Drill-down: stocks of one sector sorted by |% move| desc, each as
    dict(symbol,last,pct_change,volume,rvol,trending). Stocks not in the
    sector map are excluded; mapped constituents with no live row are
    shown with pct None at the end (so the table is never empty)."""
    live = {}
    for s in stocks or []:
        sym = str(_stock_symbol(s) or "").upper()
        if SYMBOL_SECTOR.get(sym) == sector or \
                (isinstance(s, dict) and s.get("sector") == sector) or \
                getattr(s, "sector", None) == sector:
            live[sym] = s
    rows = []
    for sym in SECTOR_STOCKS.get(sector, []):
        s = live.get(sym)
        get = (lambda k, s=s: getattr(s, k, None) if not isinstance(s, dict)
               else s.get(k)) if s is not None else (lambda k: None)
        pct = get("pct_change")
        rows.append({"symbol": sym, "sector": sector, "last": get("last"),
                     "pct_change": pct, "volume": get("volume"),
                     "rvol": get("rvol"),
                     "trending": bool(pct is not None and abs(pct) >= threshold_pct)})
    # live stocks in sector but not in representative list
    for sym, s in live.items():
        if sym not in SECTOR_STOCKS.get(sector, []):
            pct = _stock_pct(s)
            rows.append({"symbol": sym, "sector": sector,
                         "last": getattr(s, "last", None) if not isinstance(s, dict) else s.get("last"),
                         "pct_change": pct,
                         "volume": getattr(s, "volume", None) if not isinstance(s, dict) else s.get("volume"),
                         "rvol": getattr(s, "rvol", None) if not isinstance(s, dict) else s.get("rvol"),
                         "trending": bool(pct is not None and abs(pct) >= threshold_pct)})
    return sorted(rows, key=lambda r: -(abs(r["pct_change"])
                                        if r["pct_change"] is not None else -1))


def trending_stocks(stocks, threshold_pct=2.0, top_n=10):
    """|move|>=threshold stocks with sector attached, sorted |move| desc."""
    out = []
    for s in stocks or []:
        pct, sym = _stock_pct(s), str(_stock_symbol(s) or "").upper()
        if pct is None or abs(pct) < threshold_pct or not sym:
            continue
        out.append({"symbol": sym, "sector": SYMBOL_SECTOR.get(sym, "—"),
                    "last": getattr(s, "last", None) if not isinstance(s, dict) else s.get("last"),
                    "pct_change": pct,
                    "volume": getattr(s, "volume", None) if not isinstance(s, dict) else s.get("volume")})
    return sorted(out, key=lambda r: -abs(r["pct_change"]))[:top_n]


def demo_sector_stocks():
    """DEMO stock rows (real symbols, synthetic % -- label DEMO in UI)."""
    raw = [("TCS", 4231.5, 2.84), ("INFY", 1892.0, 2.31), ("HCLTECH", 1710.0, 1.42),
           ("WIPRO", 548.0, -0.62), ("HDFCBANK", 1745.0, 1.18),
           ("ICICIBANK", 1284.0, 0.94), ("SBIN", 812.0, -1.36),
           ("TATASTEEL", 158.4, -2.74), ("JSWSTEEL", 942.0, -2.18),
           ("HINDALCO", 684.0, -1.55), ("MARUTI", 12480.0, 1.06),
           ("M&M", 3120.0, 2.42), ("SUNPHARMA", 1784.0, 0.58),
           ("DLF", 826.0, -2.91), ("GODREJPROP", 2412.0, -2.33),
           ("RELIANCE", 2984.0, -0.84), ("ITC", 512.0, 0.44),
           ("BHARTIARTL", 1642.0, -1.12), ("LT", 3648.0, 0.72),
           ("TITAN", 3312.0, 1.64)]
    return [{"symbol": s, "last": last, "pct_change": pct,
             "volume": 1000000, "rvol": None} for s, last, pct in raw]
