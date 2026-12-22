"""把盤中版帳戶整理成看板的 live_*.json（每天取最後一筆總資產）。用法: export_live2.py OUT_DIR"""
import json, os, sys
D = os.path.dirname(os.path.abspath(__file__)); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
PL = json.load(open(os.path.join(D, "players", "players.json")))
S = {k: json.load(open(os.path.join(D, "players2", k, "state.json"))) for k in PL}
def w(n, rows, meta=None): json.dump({"rows": rows, **({"meta": meta} if meta else {})}, open(os.path.join(out, f"live_{n}.json"), "w"), ensure_ascii=False)
hist = []; daily_b = {}  # (組名, 日期) → 懶人隊
GN = lambda s: "懶人隊" if s["start"] == 3000 else f"懶人隊・{s['start']//10000:.0f}萬"
for k, s in S.items():
    daily = {}
    for h in s["history"]: daily[h["time"][:10]] = h; daily_b[(GN(s), s["start"], h["time"][:10])] = h["bench"]
    for d, h in sorted(daily.items()):
        hist.append({"日期": d, "選手": PL[k]["name"], "總資產": h["value"], "報酬率": round((h["value"] / s["start"] - 1) * 100, 2)})
for (g, st, d), b in sorted(daily_b.items()): hist.append({"日期": d, "選手": g, "總資產": b, "報酬率": round((b / st - 1) * 100, 2)})
code = lambda f: open(os.path.join(D, f)).read()
w("history", hist, [{"label": f, "value": code(f), "type": "code", "lang": "python"} for f in ["live2.py", "export_live2.py", "migrate2.py"]]
  + [{"label": "players.json", "value": code("players/players.json"), "type": "code", "lang": "json"},
     {"label": "live2_brief.txt", "value": code("live2_brief.txt"), "type": "code", "lang": "text"}]
  + [{"label": f"state2-{k}.json", "value": json.dumps(s, ensure_ascii=False), "type": "code", "lang": "json"} for k, s in S.items()])
w("players", [{"選手": v["name"], "規則": v["rule"]} for v in PL.values()] + [{"選手": "懶人隊", "規則": "對照組（3,000 元）：12/22 開盤把錢全部買 0050，之後什麼都不做。"}, {"選手": "懶人隊・3萬", "規則": "對照組（30,000 元）：12/23 開盤把錢全部買 0050，之後什麼都不做。"}])
hold, trades, journal = [], [], []
for k, s in S.items():
    n = PL[k]["name"]
    for c, h in s["holdings"].items():
        hold.append({"選手": n, "代號": c, "名稱": h["name"], "股數": h["shares"], "成本": round(h["cost_twd"]), "收盤價": h.get("last"),
                     "市值": None, "損益": None})
    hold.append({"選手": n, "代號": "現金", "名稱": f"台幣 {s['cash']['TWD']:,.0f}／美元 {s['cash']['USD']:,.2f}", "股數": None, "成本": None, "收盤價": None, "市值": round(s["cash"]["TWD"]), "損益": None})
    for i, t in enumerate(s["trades"]):
        trades.append({"選手": n, "編號": i + 1, "日期": t["time"], "下單日": t["time"], "買賣": {"buy": "買", "sell": "賣", "fx": "換匯"}.get(t["side"], t["side"]),
                       "代號": t["code"], "名稱": t["name"], "股數": t["shares"], "成交價": t["price"], "手續費": t.get("fee", 0), "稅": t.get("tax", 0), "狀態": f"成交（{t['ccy']}）", "理由": t.get("reason", "")})
    for i, j in enumerate(s["journal"]): journal.append({"選手": n, "編號": i + 1, "日期": j.get("time") or j.get("date"), "想法": j["text"]})
w("holdings", hold); w("trades", trades); w("journal", journal)
print("ok")
