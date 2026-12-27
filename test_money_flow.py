"""python3 test_money_flow.py  (no login, no Streamlit)"""
import money_flow as mf

def q(ltp, vol, bid=99.95, ask=100.05, n=20000):
    return {"NSE:ABC": {"last_price": ltp, "volume": vol, "average_price": 99.0, "ohlc": {"close": 98},
            "depth": {"buy": [{"price": bid, "quantity": n}], "sell": [{"price": ask, "quantity": n}]}}}

T = 1_798_000_000.0
b = mf.FlowBook(); b.update(q(100, 1000), T)
assert b.row("ABC")["buy"] == 0                      # day volume before we started is never attributed
b.update(q(100.05, 1500), T + 3);  assert b.row("ABC")["buy"] == 500
b.update(q(99.95, 1700), T + 6);   assert b.row("ABC")["sell"] == 200
b.update(q(99.95, 1700), T + 9);   assert b.row("ABC")["sell"] == 200
b.update(q(100.05, 9000), T + 60); assert b.row("ABC")["buy"] == 500    # short gap: its volume is not attributed, the window is kept
b.update(q(100.05, 9500), T + 600); assert b.row("ABC")["buy"] == 0     # long gap: window restarts
b = mf.FlowBook()
for i in range(40):
    b.update(q(100 + i * .01, 1000 + i * 100, bid=99.99 + i * .01, ask=100.01 + i * .01), T + i * 3)
r = b.row("ABC"); assert r["state"] == "BUYERS", r
b.update(q(100.4, 6000, n=10), T + 120); assert b.row("ABC")["state"] == "THIN"
assert mf.parse_quote({"last_price": 0}) is None
assert mf.classify(100, {"bids": [], "asks": [], "ltp": 100}) == 0
d = mf.DemoMarket(["ABC", "XYZ"], seed=1); b = mf.FlowBook()
for i in range(50):
    b.update(d.quote(["NSE:ABC", "NSE:XYZ"]), T + i * 3)
assert len(b.top(10)) == 2
print("money_flow: all checks passed")
