# paper のダッシュボード（2026-12-22 22:25 JST、オーナー指示）

オーナー：「本番ダッシュボードの下に paper のダッシュボードもほしい。同じ項目で利益なども見れるように」

- 場所：同じページの下半分（`index.html`・`docs/index.html`）。数字は `tools/live_now.py` の `paper_view`（1 分ごと）。
- 利益に数えるのは、本番と同じ取引の eth_call でプラスを確かめた単位（totals.positive_verified）だけ。12-22 22:00 の値で 4 単位・28 回・10.47 ドル。
- 数えないもの：試し実行をしていない単位の est_net_usd。例：ds_thin_backrun_gnosis 26,018 ドル、ds_sonic_63b7_owncall −52,520 ドル。足すと実態と離れる。「計算だけ」と表示する。
- 10.47 ドルのうち 10.40 ドルは fb_morpho_hold_arb・fb_morpho_hold_base。arb は 8 回とも相手が先（race_cum lost 8）、base は先 5・後 57。本番で同じ額が入る見込みは低い。
- 今日の分と出来事は、反映してからの差を足す（前の分は無い）。
