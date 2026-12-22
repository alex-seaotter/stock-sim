"""把原本的 5 隊帳戶搬到盤中版：昨晚的待成交單用今天台股開盤價成交，懶人隊今天開盤買 0050。"""
import json, os, sys, math, importlib.util, datetime
D = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("live2", os.path.join(D, "live2.py")); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
TODAY = L.now().strftime("%Y-%m-%d")
def today_open(code):
    q = L.quote(code)
    if q and q.get("open"): return q["open"], q["name"]
    if q and q.get("price") and q.get("open_now"):
        print("  ", code, "沒有開盤價欄位，改用目前成交價", q["price"], "（", q["time"], "）"); return q["price"], q["name"]
    return None, None
def _unused(code):
    r = L.chart(L.sym(code), "1d", "1m")
    q = r["indicators"]["quote"][0]
    for i, ts in enumerate(r.get("timestamp") or []):
        if datetime.datetime.fromtimestamp(ts, L.TZ).strftime("%Y-%m-%d") == TODAY and q["open"][i]:
            return round(q["open"][i], 2), r["meta"].get("shortName") or code
    return None, None
PL = json.load(open(os.path.join(D, "players", "players.json")))
for team in PL:
    old = json.load(open(os.path.join(D, "players", team, "state.json")))
    s = {"start": 3000, "cash": {"TWD": 3000.0, "USD": 0.0}, "holdings": {}, "trades": [], "journal": old["journal"][:], "history": [{"time": "2026-12-21 13:30", "value": 3000, "bench": 3000}],
         "bench": {"code": "0050", "shares": 0, "cash": 3000.0}, "note": "12/21 收盤是起跑線；12/22 起改成盤中每小時交易、可買美股"}
    for o in old["pending"]:
        p, name = today_open(o["code"])
        if not p: print(team, o["code"], "抓不到開盤價"); continue
        n = o["shares"]; amt = p * n
        while n > 0 and p * n + L.fee(p * n) > s["cash"]["TWD"]: n -= 1
        if n <= 0: continue
        amt = p * n; f = L.fee(amt); s["cash"]["TWD"] -= amt + f
        h = s["holdings"].setdefault(o["code"], {"shares": 0, "cost_twd": 0, "ccy": "TWD", "name": o["name"]})
        h["shares"] += n; h["cost_twd"] += amt + f
        s["trades"].append({"time": f"{TODAY} 09:00", "side": "buy", "code": o["code"], "name": o["name"], "shares": n, "price": p, "ccy": "TWD", "fee": f, "tax": 0, "reason": o["reason"] + "（12/21 晚上下單，12/22 開盤價成交）"})
        print(team, "成交", o["code"], n, "@", p)
    p, _ = today_open("0050"); b = s["bench"]; n = int(b["cash"] // p)
    while n > 0 and p * n + L.fee(p * n) > b["cash"]: n -= 1
    b.update(shares=n, cash=b["cash"] - p * n - L.fee(p * n), buy_price=p, buy_date=TODAY)
    os.makedirs(os.path.join(D, "players2", team), exist_ok=True)
    json.dump(s, open(os.path.join(D, "players2", team, "state.json"), "w"), ensure_ascii=False, indent=1)
print("懶人隊 0050", n, "股 @", p)
