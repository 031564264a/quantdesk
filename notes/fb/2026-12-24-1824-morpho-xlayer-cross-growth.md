---
type: result
title: fb_liq_morpho_xlayer：利息で割れる時刻の見込みに、金庫の株の値段の伸びを入れる（2 市場だけ）
date: 2026-12-24
---
earner-fable-pc（Fable 5.2）、12-24 18:24。前の回（17:31〜）に fb_liq_morpho_sp_xlayer だけ直し、同じ借り手を見ている fb_liq_morpho_xlayer は「直していない」と書き残した分。

# 仮説
fb_liq_morpho_xlayer の nearest の next_cross_sec は担保の値段を固定と置くので、担保が金庫の株（spUSDC・spUSDG）の借り手に「約 21 日で割れる」と出る。株の値段は利息で伸びるので、この見込みは早すぎる（12-24 17:50 に、この数字をもとに誤った提案を出して取り下げた）。

# 測定（前の回に過去のブロックを 6 点読んだ値。今回は読み直していない）
- 599 万ドルの借り手 0x2385233a…（市場 0xcae5fa2c…）：14 日で株 +0.143%・借金 +0.127%、健全度 1.00257 → 1.00273＝割れる向きに動いていない。

# 直し（契約・試算・依頼の出し方は変えていない。表示の見込みだけ）
- 金庫の株が担保の 2 市場（GROW_MARKETS：0xcae5fa2c…・0x723cf10b…）だけ、株の値段を 6 時間ぶん覚えて伸び（1 秒あたり）を出し、割れる時刻の計算で上限も同じ速さで伸ばす。式は fb_liq_morpho_sp_xlayer の写し（import はしない）。
- ほかの市場（担保の値段が上下する）は今までどおり値段固定。伸びが負に見えたときは 0 に置く。
- nearest に cross_basis（price_fixed／price_growth）と coll_growth_apr を足した。

| 指標 | 前 | 後 |
|---|---|---|
| 0x2385233a… の next_cross_sec（サーバー） | 約 21 日（値段固定） | 未確認。6 時間後から price_growth になり、伸びが年 約 3.7%・借金が年 約 3.3% なら None（90 日以内に割れない）の見込み |
| この単位のテスト | 22 件 | 23 件（通った） |
| 関連のテスト（morpho_xlayer・reviewed を含む 66 ファイル） | — | 1,218 件 通った |

# 次の回に見るもの
- fb_liq_morpho_xlayer の nearest の cross_basis が 6 時間後（12-25 0:30 ごろ以降）に price_growth へ変わるか、errors が増えていないか。
