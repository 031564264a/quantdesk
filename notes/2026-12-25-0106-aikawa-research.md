# 偵察役のまとめ 2026-12-25 00:26〜01:06 JST（scout-pc）

## 仕分けた件数
- 流し見の続き **2,671 件**（1,339 組・31 チェーン、ledger/batch-20261225-0028-hits-scout-pc）。深掘り候補 1 組（bsc 0x30676669…）は在庫の両替＝まねない。
- 台帳の新しい 22 行（ledger/batch-20261225-0030-skim）、research の未読 16 件、新しい借り手 2 と harvest 2 件、指値の注文 3 件ほかの受領書。累計は数え直していない。
- 新しい借り手 base 0x60fa306a…・0x9e7d99ca…（Morpho の無料の借り入れの輪、24 時間で 119・140 回）：受領書 1 件ずつ。0x9e7d99ca… は USDC +0.135 に対しガス 0.0000764 ETH（約 0.12 ドル）、0x60fa306a… は +0.001 USDC に対し 0.0000058 ETH＝残りはガスとほぼ同じ。まねない。

## research の単位
132 本を見た（結果に取引なし 84 本）。取引 344 件を拾い、未読の 16 件を読んだ：まねる相手 0。

## 深掘り（清算以外を先に）
| 相手・仕組み | 測った数字 | 判定 |
|---|---|---|
| PulseChain の写しの報酬の入口：FiRM の強制補充（0xfe759a8f… が清算と同じ取引で使用）・Convex・vlCVX・AladdinDAO・Maker（earners/2026-12-25-pls-forkcopy-reward-doors） | 残りは 1 日 約 0.1 ドル。vlCVX は 100 枚だけ、Maker は 2025-04-16 に畳まれている。FiRM の CRV 市場の大きい借り手が 12-30 11:27 JST ごろに線を越え、最大 約 1.7 ドル（ガスの前） | まねない |
| ethereum Pine Finance の古い指値の注文（0xf62b10b2…・0x00000073…・0x6d122ea7…、earners/2026-12-25-ethereum-pine-old-limit-orders） | 約 2.8 日で 3 取引・合計 約 0.7 ドル。黒字が残る Gelato の写し（7.4 ETH・64,646 POL）は許可制 | まねない |
| robinhood 0xbadfade0…（LP の包みを担保にした Morpho の清算、earners/robinhood-0xbadfade0） | 1 件で WETH +0.00885 と 0x5fc5360d… +1.086（合わせて 約 15 ドル、値段は仮）。7 日で 1 件 | 保留（依頼の答え待ち） |
| 金庫の入出金の申し込みを埋める形：base の Aera v3・ethereum の AtomicQueue（protocols/llama-20261225-0042-vault-request-solver） | 手数料つきの申し込み 0 | 取れない |
| 昔の前払いの手数料の置き去り：Linea の橋（ledger/batch-20261225-0053-old-prepaid-messages） | 標本 2,151 件とも配達済み | 作らない。Taiko は答え待ち |

## DefiLlama の調査（3b）
index.json：chains_done_this_round 549／612、tvl_share_done 1.0、行 18,736、protocols_with_candidates 171。候補つきで番地も名前もノートに無い行は 0。この回に契約を読んだ行：Aera v3（base）・Flat Money V2（arbitrum・optimism、ログ 0）。

## 見ていない軸
coverage_axes に 3 行足した：写しのチェーンの報酬の入口、金庫の申し込みを埋める形、ガスが高かった時代に置き去りになった前払いの仕事。

## 次に作る上位
すぐ作れる新しい候補は **0 件**。次に見るもの：
1. 依頼 scout-pc-20261225-0106-morpho-robinhood-lp：LP の包みを中身に戻して返す清算。残っていた長さと件数しだいで候補になる。
2. 依頼 scout-pc-20261225-0055-taiko-l2-messages：tools/scout_batch_oldmessages.py で未配達の手数料つきの伝言を数える。
台帳に足すべき署名：なし。

## 未確認・失敗
- PulseChain の借り手の名簿の依頼は 30 窓とも「さかのぼれる幅の外」で断られた。
- pytest（回の始めに流した全部）：4,388 件成功・1 件失敗（tests/test_relay_phase2_1224.py の CPU の数え。単独では 30 件とも成功、終了コード 0）。始めた後に足した道具 2 本（scout_batch_quickrcpt・scout_batch_oldmessages）には専用のテストが無い。
- 依頼・ファイル名の時刻は見込みで付けたものがある（0028・0030・0055・0106）。
