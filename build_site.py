#!/usr/bin/env python3
"""把 5 隊的帳戶做成一個靜態網頁 docs/index.html（GitHub Pages 會自動顯示）。用法: build_site.py"""
import json, os, html, datetime
D = os.path.dirname(os.path.abspath(__file__))
TZ = datetime.timezone(datetime.timedelta(hours=8))
PL = json.load(open(os.path.join(D, "players", "players.json")))
S = {k: json.load(open(os.path.join(D, "players2", k, "state.json"))) for k in PL}
R = {}
for k in PL:
    p = os.path.join(D, "players2", k, "rules.json")
    R[k] = json.load(open(p)) if os.path.exists(p) else {}
e = lambda x: html.escape(str(x))

teams = []
for k, s in S.items():
    h = s["history"][-1] if s["history"] else {"value": s["start"], "bench": s["start"], "time": "-"}
    teams.append({"id": k, "name": PL[k]["name"], "rule": PL[k]["rule"], "value": h["value"], "time": h["time"], "start": s["start"],
                  "ret": (h["value"] / s["start"] - 1) * 100, "cash": s["cash"], "holdings": s["holdings"], "active_from": s.get("active_from", ""),
                  "hist": [[x["time"], round((x["value"] / s["start"] - 1) * 100, 3)] for x in s["history"]], "note": R[k].get("note", "")})
GROUPS = []
for st in sorted({t["start"] for t in teams}):
    g = [t for t in teams if t["start"] == st]; g.sort(key=lambda t: -t["ret"])
    bh = {}
    for k, s in S.items():
        if s["start"] == st:
            for x in s["history"]: bh[x["time"]] = x["bench"]
    bhist = sorted(bh.items()); bv = bhist[-1][1] if bhist else st
    GROUPS.append({"start": st, "teams": g, "bench": {"name": "懶人隊（全買 0050 不動）", "hist": [[t, round((v / st - 1) * 100, 3)] for t, v in bhist]}, "bv": bv})
teams.sort(key=lambda t: -t["ret"])
started = [t for t in teams if not (t["active_from"] and t["time"] < t["active_from"])]
updated = max((t["time"] for t in started), default="-")

trades = sorted(([PL[k]["name"], t] for k, s in S.items() for t in s["trades"]), key=lambda x: x[1]["time"], reverse=True)[:40]
journal = sorted(([PL[k]["name"], j] for k, s in S.items() for j in s["journal"]), key=lambda x: x[1].get("time") or x[1].get("date") or "", reverse=True)[:30]

sections = ""
for gi, G in enumerate(GROUPS):
    st, bv = G["start"], G["bv"]
    rows = "".join(
        f"<tr><td>{i+1}</td><td><b>{e(t['name'])}</b>{'<br><small class=sub>'+e(t['active_from'])+' 起</small>' if t['active_from'] and t['time'] < t['active_from'] else ''}</td><td class=n>{t['value']:,.0f}</td>"
        f"<td class='n {'up' if t['ret']>=0 else 'dn'}'>{t['ret']:+.2f}%</td>"
        f"<td class='n {'up' if t['value']>=bv else 'dn'}'>{t['value']-bv:+,.0f}</td></tr>" for i, t in enumerate(G["teams"]))
    rows += f"<tr class=bench><td></td><td>懶人隊（全買 0050 不動）</td><td class=n>{bv:,.0f}</td><td class=n>{(bv/st-1)*100:+.2f}%</td><td class=n>—</td></tr>"
    sections += (f"<h2>本金 {st:,} 元組</h2><div class=top><div><svg class=chart data-g={gi}></svg><div class=legend data-g={gi}></div></div>"
                 f"<div><table><tr><th>#</th><th>隊伍</th><th class=n>總資產</th><th class=n>報酬</th><th class=n>比懶人隊</th></tr>{rows}</table></div></div>")
cards = ""
for t in teams:
    hl = "".join(f"<li>{e(c)} {e(h['name'])}：{h['shares']} 股（成本 {h['cost_twd']:,.0f}，現價 {e(h.get('last','-'))}）</li>" for c, h in t["holdings"].items())
    hl += f"<li>現金：台幣 {t['cash']['TWD']:,.0f}／美元 {t['cash']['USD']:,.2f}</li>"
    cards += f"<section class=card><h3>{e(t['name'])} <small>{t['value']:,.0f} 元</small></h3><p class=rule>{e(t['rule'])}</p><ul>{hl}</ul>" + (f"<p class=note>機器人規則：{e(t['note'])}</p>" if t["note"] else "") + "</section>"

tr = "".join(f"<tr><td>{e(t['time'])}</td><td>{e(n)}</td><td>{ {'buy':'買','sell':'賣','fx':'換匯'}.get(t['side'], e(t['side'])) }</td><td>{e(t['code'])} {e(t['name'])}</td><td class=n>{e(t['shares'])}</td><td class=n>{e(t['price'])}</td><td>{e(t.get('reason',''))}</td></tr>" for n, t in trades) or "<tr><td colspan=7>還沒有交易</td></tr>"
jr = "".join(f"<li><b>{e(n)}</b> <small>{e(j.get('time') or j.get('date'))}</small><br>{e(j['text'])}</li>" for n, j in journal)

data = json.dumps([{"teams": [{"name": t["name"], "hist": t["hist"]} for t in G["teams"]], "bench": G["bench"]} for G in GROUPS], ensure_ascii=False).replace("</", "<\\/")
now = datetime.datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
lead = started[0] if started else None
title = f"{lead['name']}報酬率最高（{lead['ret']:+.2f}%）" if lead else "模擬比賽"

page = f"""<!DOCTYPE html><html lang=zh-Hant><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>台股＋美股模擬比賽</title>
<link rel=preconnect href=https://fonts.googleapis.com><link href="https://fonts.googleapis.com/css2?family=Libre+Caslon+Text&family=Inter:wght@400;600&family=Noto+Sans+TC:wght@400;700&display=swap" rel=stylesheet>
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0d1416);--ink:light-dark(#14161a,#e8ecee);--mute:light-dark(#5b6168,#9aa4aa);--acc:#0b5d63;--acc2:light-dark(#0b5d63,#5fc4cb);--rule:light-dark(#dfe2e5,#26343a);--up:light-dark(#b3261e,#ff7a70);--dn:light-dark(#1b7a3a,#5fd38a)}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 Inter,"Noto Sans TC",sans-serif}}
main{{max-width:1240px;margin:auto;padding:24px 16px 60px}}h1{{font:400 clamp(30px,5vw,48px)/1.1 "Libre Caslon Text","Noto Sans TC",serif;margin:8px 0}}
h2{{font-size:20px;margin:36px 0 8px;border-top:2px solid var(--ink);padding-top:10px}}.sub{{color:var(--mute)}}
.top{{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:24px;align-items:start}}@media(max-width:800px){{.top{{grid-template-columns:minmax(0,1fr)}}}}
svg{{width:100%;height:320px;display:block}}table{{width:100%;border-collapse:collapse}}td,th{{padding:6px 8px;}}th{{white-space:nowrap}}td,th{{border-bottom:1px solid var(--rule);text-align:left;vertical-align:top}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}.up{{color:var(--up)}}.dn{{color:var(--dn)}}.bench td{{color:var(--mute)}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}}.card{{border-top:4px solid var(--acc);padding:8px 0}}
.card h3{{margin:4px 0}}.card small{{color:var(--acc2);font-weight:600}}.rule,.note{{color:var(--mute);font-size:14px}}ul{{padding-left:18px}}
.scroll{{overflow-x:auto}}.legend span{{margin-right:14px;font-size:14px;white-space:nowrap}}.legend i{{display:inline-block;width:12px;height:3px;margin-right:4px;vertical-align:middle}}
#j li{{margin-bottom:12px}}
</style></head><body><main>
<p class=sub>台股＋美股模擬比賽（假錢，3,000 元組從 12/22、30,000 元組從 12/23 開始，比到 2027-01-05）</p>
<h1>{e(title)}</h1>
<p class=sub>最後一筆資料：{e(updated)}（台北時間）｜網頁更新：{now}｜GitHub 每小時在開盤時間自動跑機器人</p>
{sections}
<p class=sub>折線圖是報酬率（%）。總資產已先扣掉賣出時要付的手續費和稅。紅色是賺、綠色是賠（台股習慣）。每一組都跟自己那組的懶人隊比。</p>
<h2>各隊現在拿著什麼</h2><div class=cards>{cards}</div>
<h2>最近的交易</h2><div class=scroll><table><tr><th>時間</th><th>隊伍</th><th>買賣</th><th>股票</th><th class=n>股數</th><th class=n>價格</th><th>理由</th></tr>{tr}</table></div>
<h2>最近的日記</h2><ul id=j>{jr}</ul>
</main><script>{{
const DG={data};const C=["#0b5d63","#d9480f","#7048e8","#2b8a3e","#c2255c"];
function draw(svg,D,lgEl){{const W=svg.clientWidth,H=320,P=48;const all=D.teams.map((t,i)=>({{n:t.name,c:C[i%5],h:t.hist}})).concat([{{n:D.bench.name,c:"#888",h:D.bench.hist,d:1}}]);
const ts=[...new Set(all.flatMap(s=>s.h.map(x=>x[0])))].sort();const vs=all.flatMap(s=>s.h.map(x=>x[1]));if(!ts.length){{svg.innerHTML='<text x=10 y=30 fill="currentColor" opacity=".6">還沒有資料</text>';return}}
let lo=Math.min(0,...vs),hi=Math.max(0,...vs);const pad=(hi-lo)*.1||0.5;lo-=pad;hi+=pad;
const X=t=>P+(ts.length<2?0:ts.indexOf(t)/(ts.length-1))*(W-P-10),Y=v=>10+(hi-v)/(hi-lo)*(H-40);
let g="";for(let k=0;k<5;k++){{const v=lo+(hi-lo)*k/4;g+=`<line x1=${{P}} x2=${{W-10}} y1=${{Y(v)}} y2=${{Y(v)}} stroke="currentColor" opacity=".12"/><text x=4 y=${{Y(v)+4}} font-size=12 fill="currentColor" opacity=".6">${{v.toFixed(1)}}%</text>`}}
g+=`<line x1=${{P}} x2=${{W-10}} y1=${{Y(0)}} y2=${{Y(0)}} stroke="currentColor" opacity=".35"/>`;
g+=`<text x=${{P}} y=${{H-8}} font-size=12 fill="currentColor" opacity=".6">${{ts[0].slice(5)}}</text><text x=${{W-10}} y=${{H-8}} font-size=12 text-anchor=end fill="currentColor" opacity=".6">${{ts[ts.length-1].slice(5)}}</text>`;
for(const s of all)g+=`<polyline fill=none stroke="${{s.c}}" stroke-width=${{s.d?1.5:2.2}} ${{s.d?'stroke-dasharray="5 4"':''}} points="${{s.h.map(x=>X(x[0])+","+Y(x[1])).join(" ")}}"/>`;
svg.innerHTML=g;lgEl.innerHTML=all.map(s=>`<span><i style="background:${{s.c}}"></i>${{s.n.replace(/[&<>]/g,"")}}</span>`).join("")}}
document.querySelectorAll("svg.chart").forEach(svg=>{{const gi=+svg.dataset.g;const lg=document.querySelector(`.legend[data-g="${{gi}}"]`);const f=()=>draw(svg,DG[gi],lg);new ResizeObserver(f).observe(svg);f()}});
}}</script></body></html>"""
os.makedirs(os.path.join(D, "docs"), exist_ok=True)
open(os.path.join(D, "docs", "index.html"), "w").write(page)
open(os.path.join(D, "docs", ".nojekyll"), "w").write("")
print("網頁已更新：docs/index.html")
json.dump({"updated": now, "players": PL, "state": S, "rules": R}, open(os.path.join(D, "docs", "data.json"), "w"), ensure_ascii=False)
