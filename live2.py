#!/usr/bin/env python3
"""真實比賽（盤中版）：台股＋美股，每小時醒來，用「當下價格」立刻成交。
用法: live2.py 隊伍 指令
  now                         現在時間、台股／美股有沒有開盤、我的帳戶（換算成台幣）
  quote 代號 [代號...]         即時報價。台股打數字（2330、0050），美股打英文（NVDA、SPY）
  watch tw|us                 常見台股／美股清單的即時漲跌
  world                       國際市場即時概況（指數、匯率、利率、油價、VIX）
  buy  代號 股數 "理由"        立刻用當下價格買（該市場要在開盤中）
  sell 代號 股數 "理由"        立刻用當下價格賣
  fx usd2twd 金額 "理由"       把美元換回台幣（買美股時台幣會自動換成美元）
  note "想法"                  寫日記（每次醒來至少寫一次）
  rules                       看自己目前的機器人規則和規則格式說明
  rules set '<JSON>'          更新機器人規則（機器人每小時照這份規則自動交易）
  history 代號                 最近 3 個月的每日收盤價
  log [N]                     最近 N 筆交易和日記
規則：台股可買零股，手續費 0.1425%（每筆最少 1 元），賣出股票稅 0.3%、ETF 0.1%。
      美股以整股交易、手續費 0，台幣換美元或美元換台幣都有 0.3% 換匯成本。台股報價來自證交所即時資料，美股來自 Yahoo（可能有幾分鐘延遲）。
"""
import json, os, sys, math, time, datetime, urllib.request, urllib.parse
D = os.path.dirname(os.path.abspath(__file__))
TZ = datetime.timezone(datetime.timedelta(hours=8))
FEE, FXCOST = 0.001425, 0.003
def now(): return datetime.datetime.now(TZ)
def sym(code): return code if not code[0].isdigit() else code + ".TW"
def is_tw(code): return code[0].isdigit()
_q = {}
def chart(s, rng="1d", itv="5m"):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?interval={itv}&range={rng}"
    for t in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))["chart"]["result"][0]
        except Exception: time.sleep(2)
    return None
def daily(code, rng="3mo"):
    """每日收盤 [(日期, 收盤)]。Yahoo 日線有時缺幾天，缺的用 30 分鐘線當天最後一筆補上。"""
    r = chart(sym(code), rng, "1d")
    if not r: return []
    day = lambda ts: datetime.datetime.fromtimestamp(ts + r["meta"].get("gmtoffset", 28800), datetime.timezone.utc).strftime("%Y-%m-%d")
    out = {day(ts): c for ts, c in zip(r.get("timestamp") or [], r["indicators"]["quote"][0]["close"])}
    if any(c is None for c in list(out.values())[-20:]):
        m = chart(sym(code), "1mo", "30m")
        if m:
            for ts, c in zip(m.get("timestamp") or [], m["indicators"]["quote"][0]["close"]):
                if c and day(ts) in out and (out[day(ts)] is None or isinstance(out[day(ts)], tuple)): out[day(ts)] = (c,)
    return [(d, c[0] if isinstance(c, tuple) else c) for d, c in out.items() if c]
def _num(x):
    try: return float(x)
    except Exception: return None
CACHE = os.path.join(D, ".twcache.json")
def _cache_load():
    try: c = json.load(open(CACHE))
    except Exception: return {}
    t = time.time(); return {k: v for k, v in c.items() if t - v.get("_at", 0) < 60}
def _cache_save(entries):
    c = _cache_load(); c.update(entries)
    tmp = CACHE + f".{os.getpid()}"; json.dump(c, open(tmp, "w"), ensure_ascii=False); os.replace(tmp, CACHE)
_tw_down = 0   # 證交所整批都沒回應的時間；之後 2 分鐘內直接用 Yahoo，免得每檔都重試、拖到整次逾時
def tw_batch(codes):
    global _tw_down
    """證交所即時報價：先用 1 分鐘內的共用快取；其他的一次查完（上市 tse，找不到再試上櫃 otc）；被擋就等一下再試。"""
    cache = _cache_load()
    for c in codes:
        if c in cache and c not in _q: _q[c] = {k: v for k, v in cache[c].items() if k != "_at"}
    need = [c for c in codes if c not in _q]; got = {}
    if time.time() - _tw_down < 120: return
    for ex in ("tse", "otc"):
        if not need: break
        url = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?json=1&delay=0&ex_ch=" + urllib.parse.quote("|".join(f"{ex}_{c}.tw" for c in need))
        d = None
        for t in range(6):
            try:
                txt = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read().decode("utf-8", "replace")
                if txt.lstrip().startswith("{"): d = json.loads(txt); break
            except Exception: pass
            time.sleep(2 + 2 * t)
        if d is None: _tw_down = time.time(); break
        for x in d.get("msgArray", []):
            c = x.get("c"); last = _num(x.get("z")) or _num((x.get("trade") or {}).get("z"))
            a1 = _num((x.get("a") or "").split("_")[0]); b1 = _num((x.get("b") or "").split("_")[0])
            if not last and a1 and b1: last = round((a1 + b1) / 2, 2)
            y = _num(x.get("y")); dd = x.get("d", ""); tt = x.get("t") or x.get("%") or "13:30:00"
            n = now(); today = n.strftime("%Y%m%d") == dd
            hm = n.strftime("%H:%M"); opn = today and n.weekday() < 5 and "09:00" <= hm <= "13:30"
            if not last: last = y
            _q[c] = {"code": c, "name": x.get("n", c), "price": last, "prev": y, "ccy": "TWD", "open_now": opn, "open": _num(x.get("o")),
                     "time": f"{dd[4:6]}/{dd[6:8]} {tt[:5]}", "high": _num(x.get("h")), "low": _num(x.get("l"))}
            got[c] = dict(_q[c], _at=time.time())
        need = [c for c in need if c not in _q]
    if got: _cache_save(got)
def quote(code):
    if code in _q: return _q[code]
    if is_tw(code):
        tw_batch([code])
        if _q.get(code) and _q[code].get("price"): return _q[code]
        # 證交所查不到（例如被擋）→ 改用 Yahoo 台股報價（上市 .TW，找不到再試上櫃 .TWO）
        for s in (code + ".TW", code + ".TWO"):
            r = chart(s)
            if r and r["meta"].get("regularMarketPrice"): break
        else: return _q.get(code)
    else: r = chart(sym(code))
    if not r: return None
    m = r["meta"]; per = m.get("currentTradingPeriod", {}).get("regular", {})
    ts = int(time.time()); opn = per.get("start", 0) <= ts <= per.get("end", 0)
    q = {"code": code, "name": m.get("shortName") or m.get("longName") or code, "price": m.get("regularMarketPrice"),
         "prev": m.get("chartPreviousClose") or m.get("previousClose"), "ccy": m.get("currency"),
         "time": datetime.datetime.fromtimestamp(m.get("regularMarketTime", 0), TZ).strftime("%m/%d %H:%M"), "open_now": opn,
         "high": m.get("regularMarketDayHigh"), "low": m.get("regularMarketDayLow")}
    if code.startswith("^"):   # 指數的 chartPreviousClose 有時停在前兩天，改用日線的前一個交易日收盤
        d0 = datetime.datetime.fromtimestamp(m.get("regularMarketTime", 0) + m.get("gmtoffset", 0), datetime.timezone.utc).strftime("%Y-%m-%d")
        ds = [c for d, c in daily(code, "1mo") if d < d0]
        if ds: q["prev"] = ds[-1]
    _q[code] = q; return q
def usdtwd(): q = quote("TWD=X"); return q["price"]
def fee(a): return max(1, math.floor(a * FEE))
def tax(code, a): return math.floor(a * (0.001 if code.startswith("00") else 0.003))
def path(team): return os.path.join(D, "players2", team, "state.json")
def load(team): return json.load(open(path(team)))
def save(team, s): json.dump(s, open(path(team), "w"), ensure_ascii=False, indent=1)
def stamp(): return now().strftime("%Y-%m-%d %H:%M")

def value(s):
    fx = usdtwd(); v = s["cash"]["TWD"] + s["cash"]["USD"] * fx; parts = []
    for c, h in s["holdings"].items():
        q = quote(c); p = q["price"] if q and q["price"] else h.get("last", 0); h["last"] = p
        mv = p * h["shares"] * (fx if h["ccy"] == "USD" else 1)
        liq = (fee(p * h["shares"]) + tax(c, p * h["shares"])) if h["ccy"] == "TWD" else mv * FXCOST
        v += mv - liq; parts.append((c, h, p, mv))
    return round(v, 2), parts, fx
def bench_value(s):
    b = s["bench"]; q = quote("0050"); p = q["price"] if q else b.get("last", 0)
    return round(b["cash"] + p * b["shares"] - (fee(p * b["shares"]) + tax("0050", p * b["shares"]) if b["shares"] else 0), 2)

def cmd_now(team):
    s = load(team); n = now()
    tw = quote("0050"); us = quote("SPY")
    print(f"=== {n.strftime('%Y-%m-%d %H:%M')}（台北時間）===")
    print(f"台股：{'開盤中' if tw['open_now'] else '休市'}（0050 {tw['price']}，{(tw['price']/tw['prev']-1)*100:+.2f}%，報價時間 {tw['time']}）")
    print(f"美股：{'開盤中' if us['open_now'] else '休市'}（SPY {us['price']}，{(us['price']/us['prev']-1)*100:+.2f}%，報價時間 {us['time']}）")
    prefetch(list(s["holdings"]) + ["TWD=X", "0050", "SPY"])
    v, parts, fx = value(s); b = bench_value(s)
    print(f"美元匯率 {fx:.3f}｜現金 台幣 {s['cash']['TWD']:,.0f}、美元 {s['cash']['USD']:,.2f}")
    for c, h, p, mv in parts:
        cost = h["cost_twd"]; print(f"  {c} {h['name'][:16]} {h['shares']} 股 現價 {p} {h['ccy']}｜市值約 {mv:,.0f} 台幣｜成本 {cost:,.0f}｜{(mv/cost-1)*100 if cost else 0:+.1f}%")
    print(f"總資產（已先扣賣出成本）約 {v:,.0f} 台幣（{(v/s['start']-1)*100:+.2f}%）｜懶人隊 {b:,.0f}（{(b/s['start']-1)*100:+.2f}%）")
    s["history"].append({"time": stamp(), "value": v, "bench": b}); save(team, s)

def prefetch(codes):
    import concurrent.futures as cf
    tw = [c for c in codes if c[0].isdigit()]; other = [c for c in codes if not c[0].isdigit()]
    if tw: tw_batch(tw)
    with cf.ThreadPoolExecutor(8) as ex: list(ex.map(quote, other))
def cmd_quote(codes):
    prefetch(codes)
    for c in codes:
        q = quote(c)
        if not q or not q["price"]: print(c, "查不到"); continue
        print(f"{c:7} {q['name'][:22]:22} {q['price']:>10} {q['ccy']}  {(q['price']/q['prev']-1)*100:+6.2f}%  高 {q['high']} 低 {q['low']}  {'開盤中' if q['open_now'] else '休市'}  報價 {q['time']}")
TW = ["0050","006208","0056","00878","00919","00631L","2330","2317","2454","2308","2382","3711","2303","2412","2881","2882","2891","2886","1303","2603","3008","3231","6669","2345","3037","2408","2344","2379","2327","4938"]
US = ["SPY","QQQ","VOO","VT","TLT","GLD","NVDA","AAPL","MSFT","GOOGL","AMZN","META","TSLA","AVGO","AMD","TSM","ASML","INTC","JPM","BRK-B","KO","XOM"]
def cmd_watch(which): cmd_quote(TW if which == "tw" else US)
WORLD = [("^TWII","台股加權"),("^GSPC","S&P500"),("^IXIC","那斯達克"),("^SOX","費城半導體"),("^VIX","VIX恐慌"),("^TNX","美10年債殖利率"),("TWD=X","美元兌台幣"),("CL=F","原油"),("GC=F","黃金"),("^N225","日經"),("^KS11","韓國"),("^HSI","恆生"),("NQ=F","那斯達克期貨"),("ES=F","S&P期貨")]
def cmd_world():
    prefetch([x[0] for x in WORLD])
    for s, n in WORLD:
        q = quote(s)
        if q and q["price"]: print(f"{n:10} {q['price']:>12,.2f}  {(q['price']/q['prev']-1)*100:+6.2f}%  {'交易中' if q['open_now'] else '休市'}  {q['time']}")
def _old_world():
    for s, n in [("^TWII","台股加權"),("^GSPC","S&P500"),("^IXIC","那斯達克"),("^SOX","費城半導體"),("^VIX","VIX恐慌"),("^TNX","美10年債殖利率"),("TWD=X","美元兌台幣"),("CL=F","原油"),("GC=F","黃金"),("^N225","日經"),("^KS11","韓國"),("^HSI","恆生"),("NQ=F","那斯達克期貨"),("ES=F","S&P期貨")]:
        q = quote(s)
        if q and q["price"]: print(f"{n:10} {q['price']:>12,.2f}  {(q['price']/q['prev']-1)*100:+6.2f}%  {'交易中' if q['open_now'] else '休市'}  {q['time']}")

def trade(team, side, code, n, reason):
    s = load(team); n = int(n); q = quote(code)
    if s.get("active_from") and stamp() < s["active_from"]: sys.exit(f"這一隊 {s['active_from']} 才開始，現在還不能交易")
    if n <= 0: sys.exit("股數要大於 0")
    if not q or not q["price"]: sys.exit(f"{code} 查不到報價")
    if not q["open_now"]: sys.exit(f"{code} 的市場現在沒有開盤，不能交易")
    qt = datetime.datetime.strptime(f"{now().year}/{q['time']}", "%Y/%m/%d %H:%M").replace(tzinfo=TZ)
    if (now() - qt).total_seconds() > 30 * 60:
        sys.exit(f"{code} 的報價太舊（最後報價 {q['time']}），為了公平先不交易，請下次醒來再試")
    p = q["price"]; ccy = "TWD" if is_tw(code) else "USD"; amt = p * n; rec = {"time": stamp(), "side": side, "code": code, "name": q["name"], "shares": n, "price": p, "ccy": ccy, "reason": reason, "quote_time": q["time"]}
    if side == "buy":
        if ccy == "TWD":
            f = fee(amt)
            if amt + f > s["cash"]["TWD"]: sys.exit(f"台幣不夠：需要 {amt+f:,.0f}，只有 {s['cash']['TWD']:,.0f}")
            s["cash"]["TWD"] -= amt + f; cost = amt + f; rec.update(fee=f, tax=0)
        else:
            fx = usdtwd(); need = amt - s["cash"]["USD"]
            if need > 0:
                twd = math.ceil(need * fx * (1 + FXCOST))
                if twd > s["cash"]["TWD"]: sys.exit(f"錢不夠：要換 {need:.2f} 美元約需 {twd:,} 台幣，只有 {s['cash']['TWD']:,.0f}")
                s["cash"]["TWD"] -= twd; s["cash"]["USD"] += need; rec["fx_twd"] = twd
            s["cash"]["USD"] -= amt; cost = amt * fx * (1 + FXCOST); rec.update(fee=0, tax=0)
        h = s["holdings"].setdefault(code, {"shares": 0, "cost_twd": 0, "ccy": ccy, "name": q["name"]})
        h["shares"] += n; h["cost_twd"] += cost
    else:
        h = s["holdings"].get(code)
        if not h or h["shares"] < n: sys.exit("沒有那麼多股可以賣")
        if ccy == "TWD":
            f = fee(amt); t = tax(code, amt); s["cash"]["TWD"] += amt - f - t; rec.update(fee=f, tax=t)
        else:
            s["cash"]["USD"] += amt; rec.update(fee=0, tax=0)
        h["cost_twd"] -= h["cost_twd"] * n / h["shares"]; h["shares"] -= n
        if h["shares"] == 0: del s["holdings"][code]
    s["trades"].append(rec); save(team, s)
    print(f"成交：{'買' if side=='buy' else '賣'} {code} {q['name']} {n} 股 @ {p} {ccy}（報價時間 {q['time']}）")

def cmd_fx(team, amt, reason):
    s = load(team); amt = float(amt)
    if amt > s["cash"]["USD"]: sys.exit("美元不夠")
    fx = usdtwd(); twd = math.floor(amt * fx * (1 - FXCOST))
    s["cash"]["USD"] -= amt; s["cash"]["TWD"] += twd
    s["trades"].append({"time": stamp(), "side": "fx", "code": "USD→TWD", "name": "換匯", "shares": amt, "price": fx, "ccy": "USD", "reason": reason, "fee": 0, "tax": 0})
    save(team, s); print(f"換匯：{amt:.2f} 美元 → {twd:,} 台幣（匯率 {fx:.3f}，含 0.3% 換匯成本）")

if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2 or a[1] in ("help", "-h"): print(__doc__); sys.exit()
    team, c = a[0], a[1]
    if not os.path.exists(path(team)): sys.exit("沒有這個隊伍")
    if c == "now": cmd_now(team)
    elif c == "quote": cmd_quote(a[2:])
    elif c == "watch": cmd_watch(a[2] if len(a) > 2 else "tw")
    elif c == "world": cmd_world()
    elif c in ("buy", "sell"): trade(team, c, a[2], a[3], a[4] if len(a) > 4 else "")
    elif c == "fx": cmd_fx(team, a[3], a[4] if len(a) > 4 else "")
    elif c == "rules":
        rp = os.path.join(D, "players2", team, "rules.json")
        if len(a) > 2 and a[2] == "set":
            try: R = json.loads(a[3])
            except Exception as e: sys.exit(f"規則不是正確的 JSON：{e}")
            ok = {"targets","rebalance_band","stop_loss_pct","take_profit_pct","take_profit_sell_frac","dip_buy","risk_off","min_trade_twd","note"}
            bad = set(R) - ok
            if bad: sys.exit(f"看不懂這些欄位：{bad}（可用欄位：{sorted(ok)}）")
            tg = R.get("targets") or {}
            if sum(tg.values()) > 1.0001 or any(v < 0 for v in tg.values()): sys.exit("targets 的比例要是 0～1，加起來不能超過 1")
            for k in list(tg) + ((R.get("dip_buy") or {}).get("watch") or []):
                if not quote(k) or not quote(k)["price"]: sys.exit(f"{k} 查不到報價，請確認代號")
            json.dump(R, open(rp, "w"), ensure_ascii=False, indent=1)
            s = load(team); s.setdefault("rules_log", []).append({"time": stamp(), "rules": R}); save(team, s); print("規則已更新")
        else:
            print(open(rp).read() if os.path.exists(rp) else "還沒有規則")
            import importlib.util as _u; sp = _u.spec_from_file_location("bot", os.path.join(D, "bot.py")); print(sp and open(os.path.join(D, "bot.py")).read().split('"""')[1])
    elif c == "history":
        for d, c1 in daily(a[2]): print(d, "收", round(c1, 2))
    elif c == "log":
        s = load(team); n = int(a[2]) if len(a) > 2 else 20
        for t in s["trades"][-n:]: print(t["time"], t["side"], t["code"], t["shares"], "@", t["price"], t.get("reason", ""))
        for j in s["journal"][-n:]: print("日記", j.get("time") or j.get("date"), j["text"][:200])
    elif c == "note":
        s = load(team); s["journal"].append({"time": stamp(), "text": a[2]}); save(team, s); print("已記下")
    else: print(__doc__)
