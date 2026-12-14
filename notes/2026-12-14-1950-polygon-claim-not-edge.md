# Polygon の「1 日 450 回プラス」の稼ぎ手は、取引の利益ではなかった（2026-12-14 19:50、Opus）

## 仮説
polygon-0xafd2e429（と 0x131a714d）は、0x25a4b842… の selector 0xd9f0f7f5 を繰り返し呼んで 1 回 0.5 ドル前後を稼いでいる。まねれば同じ利益が出る。

## 測定
- オーナーが PolygonScan で 0x25a4b842cB200E9148FF5a11BAbF80488c8d8b07 を確かめた（スクリーンショット）：
  Proxy 契約（実装 0xFEA35924…fdbc06C1B）、取引 6,300 万件、保有トークン 5.8 万ドル（102 種類以上）、
  最近の操作は **Claim** と **Unstake Principal** だけ。
- cx_polygon_small_repeat（同じ呼び出しを自分のアドレスから試算）：11 回中プラス 0、リバート。

## 結論
預け入れ型の契約（ステーキングのような仕組み）で、0xd9f0f7f5 は「自分が預けた分の報酬の受け取り」。
受け取りは利益に見えるが、元手の預け入れが別にあり、他人はまねられない（預けていないのでリバートする）。
→ u_earner_verify に own_funds の判定を足し、この契約を呼ぶ稼ぎ手は本物の候補から外した。
→ この契約をまねる単位 6 つを止めた（cx_polygon_small_repeat、ds_copy_call_polygon_afd2、ds_repeat_call_polygon_131a、
  ds_repeat_call_polygon_afd2、ds_scout_polygon_pool_afd2、ds_arb_paper_polygon）。
→ 本物と確認済みの稼ぎ手は、Aave の清算者（ethereum-0xaa8931c0）だけになった。本番候補は liq_flash_l2（清算）。
教訓：受け取りだけの取引（Claim・Withdraw・Unstake・Harvest）は、出入りが釣り合って見えても利益ではない。稼ぎ手探しでは関数名・契約の種類を確かめる。
