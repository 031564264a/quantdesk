# 稼いでいる主体：Base 0x3675abef47fd08915031a1f924cb7f253df51278（Euler v2、小口の清算）

出典：Dune 公開クエリ 8860226（Euler v2 の清算ごとの粗利とガス代、全チェーン）の保存済み結果（2026-09-29 実行、読み取りのみ）。
全体量は Dune 9244874（2026-09-04〜12-03、2026-12-04 実行）。

## 手口
- 呼び出し：送信者 0x3675abef… → 自前の契約 0x8407699e…（tx の to）。清算者（Liquidate の liquidator）は 0xecf4e632…。
  Euler 公式の清算 bot と同じ形（EVC の batch で借入 vault の liquidate(violator, collateral, repayAssets, minYield) → 担保を引き出して売却 → 返済）と見られる（関数の中身は未確認：このセッションからは RPC・エクスプローラに届かない）。
- 1回いくら・1日何回：2026-05-03〜09-25 に 27 回・活動 18 日（1 日 1.5 回）。粗利 計約 297 ドル、**中央値 0.18 ドル/回**。
  大きいのは 6/24 wstETH 担保 202 ドル（返済 1.1 万ドル）、8/21 cbBTC 27 ドル、8/24 AERO 22 ドル。reUSD 担保は割引 5〜40%（6/18 に 8.6 ドル）。
- ガス代と比べて：1 回 0.011〜0.21 ドル（中央値 約 0.02 ドル）。粗利の中央値 0.18 ドル → 小さいがプラス。live/limits.yaml（1 回 0.50 ドル）内。
- 速さ勝負か：Base の Euler v2 清算は 5〜9 月に 84 回・送信者 11、同じ分に 2 件以上は 81 分中 3 分だけ。9/4〜12/3 は 114 回・送信者 33・1 位の取り分 48%。
  ＝一騎打ちの速さ勝負ではない。Euler の割引は HF が下がるほど大きくなる（逆ダッチ）ので、先着より「いつ撃つか」の計算が効く。
- 担保：WETH・cbETH・cbBTC・AERO・reUSD・VVV・wstETH。AERO・reUSD・VVV は Uniswap より Aerodrome が主な売り場の可能性（未確認）。

## 結論：取れる候補（まねる）→ liq_paper_euler（Base・BNB・Arbitrum・Avalanche・HyperEVM）
1 回の額は小さい（平常時は数十セント）。急落日と、割引の大きい担保（reUSD など）で数ドル〜数百ドル。
paper では担保 vault の現金（cash）と QuoterV2 の売却額で verified_net を出して確かめる。
