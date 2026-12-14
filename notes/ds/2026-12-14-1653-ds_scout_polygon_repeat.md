# ds_scout_polygon_repeat（DeepSeek 作り手、2026-12-14 16:53 JST、new_scout）

## なぜ
polygon の 0xafd2e429（ノート polygon-0xafd2e429.md で本物と確認済み）が 1 日約 450 回呼ぶ selector 0xd9f0f7f5 → 0x25a4b842 の取引を、Transfer ログ（from/to が本人）から txHash を集めて receipt で ERC20 増減を実価格(coins.llama.fi)で評価し、two-sided の純益を測る。判定役 16:20 が待つ『0xafd2e429 の dataset 20 行以上』を満たす調査で、同じ契約が他チェーンにも在るか（contract_on）も確かめ、将来の mimic 単位（Codex 優先・データ待ち）の材料にする。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md、address 0xafd2e429262bc62dbecd7f497a003944533383fc、呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07・selector 0xd9f0f7f5（450回/24h・推定+300ドル、speed unknown、本物と確認済み）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "earners": [], "latest": {"head": 99019539, "from_block": 99019239, "to_block": 99019539, "blocks_covered": 301, "txs_seen": 0, "target_calls": 0, "rows": 0, "factor": 60.0, "gwei": 275000000000, "pol_price": 0.06182, "contract_on": [], "per_call": []}}

```

# ds_scout_polygon_repeat（2026-12-14）

## 仮説
polygon 0xafd2e429（本物と確認済みノート polygon-0xafd2e429.md）は selector 0xd9f0f7f5 → 0x25a4b842 を 1 日約 450 回呼び、1 回 約 0.55 ドルを稼いでいる。したがって本人の各取引の ERC20 増減を two-sided で実価格評価すれば、gas を引いても 1 回の純益が正になり、その蓄積（rows）が mimic 単位の根拠になる。

## 測定方法
- research レーンの polygon だけを読む。eth_getLogs で Transfer（from=本人／to=本人）の txHash を集め、eth_getTransactionByHash で to=0x25a4b842 かつ input が 0xd9f0f7f5 のものに絞る。
- 各 tx の receipt で本人の ERC20 増減（received - sent）を出し、coins.llama.fi の実価格（confidence>=0.9 のみ採用）で USD 化。gas は実測 gasUsed × eth_gasPrice × POL 実価格で差し引く。
- last_block を state に持ち、毎回の空白を詰めて取り逃しを減らす。24h 外挿は factor 上限 60 倍で注記。
- tx 送信・署名・鍵・ファイル操作はしない。推定は実測（receipt の増減・実測ガス・実価格）のみ。

## 結論の見込み
- 良：rows が毎回 1〜5、24h で 20 行以上、est_profit_usd_24h が正 → Codex か DeepSeek が mimic 単位を作る（判定役 16:20 の条件）。
- 悪：errors が増え続ける／opportunities 0 のまま／net が consistently 負。負ならノートの +300ドルは片側計上の偽物で、根拠ごと捨てる。
- 副産物：contract_on で 0x25a4b842 が他チェーンに在るかが分かり、別チェーンへ広げる判断材料になる。

## 前後で比べる指標
- 前：u_earner_follow の 0xafd2e429 行数 0、ds_scout_polygon_earners は 1 標本で +299.9975（片側の疑い）。
- 後：本 scout の累計 rows（目標 20+）、two-sided の est_profit_usd_24h、positive の割合。

## 作らないもの
- 同じ手口の mimic 単位は、rows が 20 行以上たまるまで作らない（判定役の条件）。既存 cx_polygon_small_repeat と重複しないよう、本 scout は計測に徹する。
