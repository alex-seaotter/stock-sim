#!/usr/bin/env python3
"""交易機器人：照每隊的 rules.json 自動交易（不用 AI 思考）。用法: bot.py 隊伍|all
規則格式（每一項都可以省略）：
{
  "targets": {"0050": 0.6, "00878": 0.2},     目標比例（佔總資產），偏離超過 rebalance_band 就調回來
  "rebalance_band": 0.07,
  "stop_loss_pct": 8,                           任一持股比平均成本跌超過這個 % → 全部賣掉（18 小時內不會買回）
  "take_profit_pct": 10, "take_profit_sell_frac": 0.5,   漲超過這個 % → 賣掉這個比例（每筆持股只做一次）
  "dip_buy": {"watch": ["2330","NVDA"], "drop_pct": 5, "lookback_days": 5,
              "budget_twd": 1000, "take_profit_pct": 5, "max_positions": 2},
              撿便宜：觀察清單裡，現價比最近 N 天最高收盤跌超過 drop_pct → 用 budget 買進；漲 take_profit_pct 就全賣
  "risk_off": {"vix_above": 30, "index_drop_20d_pct": 10, "action": "no_new_buys"|"sell_to_cash"},
  "min_trade_twd": 100,                         小於這個金額的交易不做（省手續費）
  "note": "給自己看的說明"
}
"""
import json, os, sys, math, importlib.util, datetime, urllib.request, urllib.parse
D = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("live2", os.path.join(D, "live2.py")); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
TEAMS = list(json.load(open(os.path.join(D, "players", "players.json"))))

def daily_closes(code, days=30):
    r = L.chart(L.sym(code), "3mo", "1d")
    if not r: return []
    q = r["indicators"]["quote"][0]; out = []
    for i, ts in enumerate(r.get("timestamp") or []):
        d = datetime.datetime.fromtimestamp(ts, L.TZ).strftime("%Y-%m-%d")
        if d < L.now().strftime("%Y-%m-%d") and q["close"][i]: out.append(q["close"][i])
    return out[-days:]

def try_trade(team, side, code, n, reason, log):
    if n <= 0: return False
    try:
        L.trade(team, side, code, n, "[機器人] " + reason); log.append(f"{'買' if side=='buy' else '賣'} {code} {n} 股：{reason}"); return True
    except SystemExit as e:
        log.append(f"沒成交 {side} {code} {n}：{e}"); return False

COOLDOWN_H = 18   # 停損賣掉後，這麼多小時內不買回（剛好擋住同一個交易時段，台股、美股下一個交易日又能買）
def mark_stopped(team, code):
    s = L.load(team); s.setdefault("stopped", {})[code] = L.stamp(); L.save(team, s)
def in_cooldown(team, code):
    t = (L.load(team).get("stopped") or {}).get(code)
    return bool(t) and L.now() - datetime.datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=L.TZ) < datetime.timedelta(hours=COOLDOWN_H)

def market_open(code):
    q = L.quote(code); return bool(q and q["open_now"] and q["price"])

def run(team):
    rp = os.path.join(D, "players2", team, "rules.json")
    if not os.path.exists(rp): return f"{team}: 沒有規則，跳過"
    R = json.load(open(rp)); log = []
    s = L.load(team)
    if s.get("active_from") and L.stamp() < s["active_from"]: return f"{team}: 還沒開始（{s['active_from']} 起）"
    b0 = s["bench"]
    if not b0.get("shares") and market_open("0050"):   # 懶人隊：開始後第一次台股開盤，把錢全部買 0050
        p = L.quote("0050")["price"]; n = int(b0["cash"] // p)
        while n > 0 and p * n + L.fee(p * n) > b0["cash"]: n -= 1
        b0.update(shares=n, cash=b0["cash"] - p * n - L.fee(p * n), buy_price=p, buy_date=L.stamp()); L.save(team, s)
    L.prefetch(list(s["holdings"]) + list((R.get("targets") or {}).keys()) + ((R.get("dip_buy") or {}).get("watch") or []) + ["TWD=X", "0050", "SPY", "^VIX"])
    fx = L.usdtwd(); mt = R.get("min_trade_twd", 100)
    to_twd = lambda code, px: px * (fx if not L.is_tw(code) else 1)
    # 1) 風險開關
    risk = False; ro = R.get("risk_off") or {}
    if ro:
        vix = (L.quote("^VIX") or {}).get("price")
        if ro.get("vix_above") and vix and vix > ro["vix_above"]: risk = True; log.append(f"風險開關：VIX {vix:.1f} > {ro['vix_above']}")
        if ro.get("index_drop_20d_pct"):
            c = daily_closes("^TWII", 21); tw = (L.quote("^TWII") or {}).get("price")
            if len(c) >= 20 and tw and (tw / c[-20] - 1) * 100 < -ro["index_drop_20d_pct"]: risk = True; log.append("風險開關：台股 20 日跌幅過大")
    if risk and ro.get("action") == "sell_to_cash":
        for code, h in list(L.load(team)["holdings"].items()):
            if market_open(code): try_trade(team, "sell", code, h["shares"], "風險開關啟動，全部換現金", log)
    # 2) 停損／停利
    db = R.get("dip_buy") or {}
    for code, h in list(L.load(team)["holdings"].items()):
        if not market_open(code): continue
        q = L.quote(code); val = to_twd(code, q["price"]) * h["shares"]; pnl = (val / h["cost_twd"] - 1) * 100 if h["cost_twd"] else 0
        if R.get("stop_loss_pct") and pnl <= -R["stop_loss_pct"]:
            if try_trade(team, "sell", code, h["shares"], f"跌 {pnl:.1f}% 觸發停損 {R['stop_loss_pct']}%", log): mark_stopped(team, code)
            continue
        if h.get("dip") and db.get("take_profit_pct") and pnl >= db["take_profit_pct"]:
            try_trade(team, "sell", code, h["shares"], f"撿便宜部位漲 {pnl:.1f}% 停利", log); continue
        if R.get("take_profit_pct") and pnl >= R["take_profit_pct"] and not h.get("tp_done"):
            n = max(1, int(h["shares"] * R.get("take_profit_sell_frac", 0.5)))
            if try_trade(team, "sell", code, n, f"漲 {pnl:.1f}% 觸發停利，賣 {int(R.get('take_profit_sell_frac',0.5)*100)}%", log):
                s2 = L.load(team)
                if code in s2["holdings"]: s2["holdings"][code]["tp_done"] = True; L.save(team, s2)
    # 3) 目標比例再平衡
    tg = R.get("targets") or {}; band = R.get("rebalance_band", 0.07)
    if tg:
        total, parts, _ = L.value(L.load(team)); held = {c: to_twd(c, p) * h["shares"] for c, h, p, mv in parts}
        for code, w in sorted(tg.items(), key=lambda x: -(held.get(x[0], 0) / total - x[1])):   # 先賣多的再買少的
            if not market_open(code): continue
            cur = held.get(code, 0) / total
            if abs(cur - w) <= band: continue
            px = to_twd(code, L.quote(code)["price"]); diff = (w - cur) * total; n = int(abs(diff) // px)
            if n * px < mt: continue
            if diff < 0: try_trade(team, "sell", code, n, f"比例 {cur:.0%} 高於目標 {w:.0%}，賣回目標", log)
            elif not risk and not in_cooldown(team, code):
                s_now = L.load(team); cash = s_now["cash"]["TWD"] + s_now["cash"]["USD"] * fx / (1 + L.FXCOST)
                n = min(n, int(max(0, cash - 21) // (px * 1.004)))   # 錢不夠就買買得起的（預留手續費）
                if n * px >= mt: try_trade(team, "buy", code, n, f"比例 {cur:.0%} 低於目標 {w:.0%}，買回目標", log)
    # 4) 撿便宜
    if db.get("watch") and not risk:
        s = L.load(team); n_dip = sum(1 for h in s["holdings"].values() if h.get("dip"))
        for code in db["watch"]:
            if n_dip >= db.get("max_positions", 2): break
            if code in s["holdings"] or not market_open(code) or in_cooldown(team, code): continue
            c = daily_closes(code, db.get("lookback_days", 5)); q = L.quote(code)
            if q.get("prev"): c = (c + [q["prev"]])[-db.get("lookback_days", 5):]   # 用即時報價的昨收補上（Yahoo 台股日線有時缺最近一天）
            if not c: continue
            px = q["price"]; drop = (px / max(c) - 1) * 100
            if drop <= -db.get("drop_pct", 5):
                n = int(db.get("budget_twd", 1000) // to_twd(code, px))
                if n * to_twd(code, px) >= mt and try_trade(team, "buy", code, n, f"比 {len(c)} 日高點跌 {drop:.1f}%，撿便宜", log):
                    s = L.load(team); s["holdings"][code]["dip"] = True; L.save(team, s); n_dip += 1
    s = L.load(team); v, _, _ = L.value(s); b = L.bench_value(s)
    s["history"].append({"time": L.stamp(), "value": v, "bench": b})
    if log: s["journal"].append({"time": L.stamp(), "text": "[機器人] " + "；".join(log)})
    L.save(team, s)
    return f"{team}: {'、'.join(log) if log else '沒有動作'}｜總資產 {v:,.0f}（懶人隊 {b:,.0f}）"

if __name__ == "__main__":
    who = sys.argv[1] if len(sys.argv) > 1 else "all"
    for t in (TEAMS if who == "all" else [who]): print(run(t))
