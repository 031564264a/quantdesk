# 改善ループ 2026-12-14 00:40 JST（再実行・小さめ）：Base の Morpho 高 LIF 市場の稼ぎ手 → liq_paper_morpho_hilif に Base を追加

前回（00:29）の作業は完了・push 済みだった（git log 95a74cf）。サーバーはこの時点でまだ取り込んでいない（runner の成績表に hilif が無い）。

## 仮説
Base の LLTV 62.5% 市場（cb* 担保）には、急落日以外も含めて小口を繰り返し拾う主体がいる。

## 測定（Dune 4216704 の保存済み結果、Base・LIF > 7%、10/13〜11/12）
- 4,345 回、理論ボーナス約 130 万ドル（返済 1,059 万ドル）、清算者 224、1 位の取り分 23%。31 日すべてに清算あり。
- 上位：0x9cbb82b9（304 回、中央値 186 ドル、活動 6 日）、0x91d68269（272 回、中央値 85 ドル）、0xd12810b1（294 回、中央値 62 ドル、活動 14 日）、0xdb61a255（339 回、**中央値 7.9 ドル**、返済中央値 62 ドル）。
- 市場別の競争（同じ分に 2 者以上）：cbXRP 53%、cbETH(77%) 70%、JitoSOL 37%、SOL 29%、cbDOGE 28%、cbZEC 11%。
- 日別：急落日（10/29・10/30・11/8・11/10）に 400〜800 回、平常日は 1〜10 回。
- 未確認：cb* 担保の DEX での売却の滑り（理論ボーナスには含まれない）。

## 結論：取れる候補（小口・競争の薄い市場）。大口の奪い合いは速さ勝負で不可。
- liq_paper_morpho_hilif に Base（chain 8453、Uniswap V3 QuoterV2 0x3d4e…b76a は公式 docs の値で、オンチェーン未確認）を追加。
- Quoter にコードが無ければ no_liquidity ではなくエラーにする（アドレス違いを「売れない」と取り違えないため）。テスト追加。
- 注意：cb* の主な売り場は Aerodrome の可能性があり、Uniswap だけの見積もりは no_liquidity を多めに出しうる。多ければ Aerodrome の見積もりを足す。
- notes/earners/ に 3 件（base-0x9cbb82b9・base-0xdb61a255・base-0xd12810b1）。

## DeepSeek（15:24Z）の要点
16 本中 demote 2（arb_paper_soneium・liq_window_gold）、fix 6、wait 8。Ink は修正前の状態での判定（修正はサーバー取り込み待ち）。liq_paper_morpho の fix（HF<1 の大半が不良債権）は、hilif が不良債権を shot から外し、売却額で検算することで代わりに答える。
