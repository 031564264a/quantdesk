# 偵察役のまとめ 2026-12-24 14:06〜14:45 JST（scout-fable-pc）

## 仕分けた件数
- 流し見の続き 7,327 件（2,525 組・33 チェーン。前の回の終わり 13:28 から。名札 hits--scout-fable-pc を 14:07 に進めた）。判定：台帳にあり 1,206、台帳にあり（呼び出し先）1,095、小さい 128、公開の入口 42、確かめ済み 54。**深掘り候補 0**。「小さい」で額が大きかった ethereum 0x3976747b→0x8aeb9453（36 分に 8 回・1 回 約 436 ドル）は earners/ethereum-0x3976747b に済み（80 万の預かり証を焼いて sUSDe 708,513 を受け取る償還。受領書 0xeb99e10d… を読み直した）。
- research の新しい取引 30 件（受領書を全部読んだ。ledger/batch-20261224-1420-scout-fable-pc-research）。
- 合計 7,357 件。受領書を自分で読んだのは 33 件。累計は数え直していない。

## research の単位（0.5）
132 本を見た（結果に取引なし 90 本）。拾った取引 307 件、新しい 30 件（8 チェーン、単位 11 本）。CoW の決済 8・両替 15・片側の受け取り 5（着金・端数・値段不明）・増えない 2。受領書でプラスと言える相手 0。

## 前の回の依頼の答え
- scout-fable-pc-20261224-1309-arc-aave4-liq：前の回に書いたとおり（清算 0 件）。新しい答えは無い。

## 深掘り（見ていない軸）：準備金を割引で売る競売（名札 axis-reserve-dutch-auction）
相手：base の Moonwell（protocols/base-moonwell-reserve-auction）。**取れない**。
- 競売の印（名前は推測）は、base の直近 11 時間と 30 日前からの 23.5 万ブロック、optimism の 30 日前からの 30 万ブロックで 0 件。
- 準備金（totalReserves）は mUSDC 128,212.54→129,157.77 USDC、mWETH 21.7480→21.7584、mcbBTC 0.31027→0.31488 と、30 日のあいだ増えるだけ。
- 過去に減った 2 回の取引（0xa4bc0a15…47,427,272、0xb7f10f05…48,025,644）は、提案の実行で Safe 0x74cbb1e8…（4 人）と WETH をほどく契約へ出ていた。だれでも買える契約には入っていない。
- 名前だけで探した別の候補（Yearn の Auction、Cap の FeeAuction、Berachain の手数料の買い取り、Reserve の DutchTrade、Tarot・Yield Yak の reinvest、Tally の心づけ、HAI の当番、Venus の Converter）は、どれも notes に結論があった。新しく読んでいない。

## DefiLlama の調査（3b）
index.json：chains_done_this_round 468、tvl_share_done 1.0、protocols_with_candidates 171、行 18,200。候補つきで判定の無い行は 0（tools/scout_batch_llama_unseen.py --with-candidates）。この回に足したプロトコルのノートは 1 件（上の Moonwell）。

## coverage の 3 枠
- まねできる形の相手：None（表のまま）。
- 盲点の契約：None（表のまま）。
- 見ていない軸：準備金の競売を足した（notes/coverage_axes.md の最後の行）。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は無い（0 件）。
1. （無し）Moonwell の準備金の競売：売る物が入っていない。
2. 次の回に読む答え：scout-fb-20261224-1432-reserveauction-{base,optimism}-{0..3}、scout-fb-20261224-1433-reservesreduced-base-{0..3}。ReservesPurchased が 1 件でも出たら、買い手の受領書と割引を読む。

## 台帳に足すべき署名
- 0x3bad0c59cf2f06e7314077049f48a93578cd16f5ef92329f1dab1420a99c177e：ReservesReduced(address,uint256,uint256)（Compound 型の準備金の引き出し。確かめ済み：base の mUSDC で 3 件）。準備金がどこへ出るかの入口になる。
- 0xe566118251a7af580a18e9ae7f986da216a7f0429315bb06864fc5ab9e4e672c：ReservesPurchased(address,uint256,uint256,uint256)（推測。まだ 1 件も当たっていないので、答えが出るまで足さない）。

## 待つだけだった時間
約 4 分（答えを待つ間にテストを流した）。
