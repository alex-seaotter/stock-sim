# 台股＋美股模擬比賽（假錢）

GitHub Actions 每小時（台股、美股開盤時間）自動跑 `bot.py all`，照 `players2/*/rules.json` 幫 5 隊交易，
然後用 `build_site.py` 更新 `docs/index.html`（GitHub Pages 網頁）和 `docs/data.json`。

- 手動跑一次：Actions → 比賽機器人（每小時）→ Run workflow
- 改規則：編輯 `players2/<隊伍>/rules.json` 再 commit
- 全部都是假錢，不會動到真的錢。
