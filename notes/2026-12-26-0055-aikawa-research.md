# 偵察役のまとめ 2026-12-26 00:08〜00:55 JST（scout-pc）

**いちばん大事なこと：Polygon の放置された貸し借り EasyFi・ChumHum（どちらもノートに 0 件だった）で、12-25 23:29 に清算が約 40 件あった。1 件の手残りは小さい（計算できた 4 件でガスの後 約 0〜0.11 ドル）。EasyFi には USDT 19,497・USDC 12,986 の現金が残っているが、いま元手なしで取れる借り手は見つかっていない（読めた借り手は一部だけ）。**

## 仕分けた件数
| 所 | 件数 | 結果 |
|---|---|---|
| 流し見の続き（--claim scout-pc、12-25 22:46〜12-26 00:01） | **7,939 件・2,842 組・34 チェーン** | 深掘り候補 4 組。3 組は受領書で片道の両替か預け入れ。残り 1 組（ethereum 0x7d67dd79…）は受領書が読めず未確認 |
| research の単位 | **132 本**（結果に取引なし 81 本）・拾った取引 331 件・新しい 33 件 | 読めた 12 件でまねる相手 0。ethereum の 21 件は中継が混んで断られ、読み直しの依頼中（ledger/batch-20261226-0041-research） |
| 台帳の行 600・借り手 400 | ノートに無い行 6、借り手 0 | 清算の 3 行が EasyFi・ChumHum。harvest の 3 行は 1 行だけ読んだ（ガスと同じ）。cro の 2 行は未読 |
累計の件数は数えていない。

## 深掘り
| 相手 | チェーン | 取引 | 残った額 |
|---|---|---|---|
| 0x14280476ac7b0994745d952732048064ff6e4b38（契約 0x6aa100d5…） | polygon | 0x5cb3c9b1a6fe920ff566457efba69ce3989dce7c5c92cc0e4b435c156f1f23d6 | +0.1249 DAI、ガス 0.335 POL＝約 +0.11 ドル。元手なし |
| 0xb4b919ddea467cf55fbf0d2c28cf3eafc9b1da00（契約 0xc37184b6…） | polygon | 0xe5fc3abfbc695c72c48be4161bf69dbad7446fea11ac6c0cb6ee9172d514ebe2 | ガスの後 約 +0.8 POL＝約 0.05 ドル |
| 0xb6f06173959406b4e78f3e7cc52bb3cf251fe5f5 | tempo-presto | 0x5fd1e01dac5fe621517d4a5f321c50c762e9e2a349db350261da3cd0d498000d | 約 +0.0004 ドル（protocols/tempo-presto-tempo-fee-amm） |

直近 14 日の回数は 3 者とも測れていない。Polygon の清算は直近 45,000 ブロックのうち 32／45 区間が読めなかった。Tempo は 25 万ブロック（13／50 区間は未読）で 21 件。

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round 4／613、tvl_share_done 0.7502、protocols_with_candidates 128、いま BSC。
- 候補のある行で、ノートに無いもの 0。受領書まで読んだのは候補なしの 1 件（Tempo Fee AMM、まねない）だけ。「TVL の大きい順に 3〜6 件」は**届いていない**。

## 次に作る候補（元手なし）
1. EasyFi・ChumHum の清算（Polygon。単位 fb_liq_comp2_easyfi_poly は earner-pc が作成済み、live/ なし）。1 取引で取り消せる。換金は USDT・USDC。ただし今の見込みは 1 件 数セント。
2. 0xcb3fa413b23b12e402cfcd8fa120f983fb70d8e8（Polygon、同じ型。借金 約 5,036・現金 約 20,982 ドル）を同じ単位に足す。借り手は未確認。
3. 前の回の「Compound v3 の市場の畳み」。この回では確かめ直していない。
- 4・5 番目に挙げられる候補は無い。

## 台帳に足すべき署名
- AccrueInterest(uint256,uint256,uint256,uint256)＝0x4dec04e750ca11537cabcd8a9eab06494de08da3735bc8871cd41250e190bc04（放置された Compound v2 型を見つける印）、Tempo の RebalanceSwap＝0x1e9bc167ac8bc86f20f6d5c4c24338e554a9ae0f92faa67d1e2f59fe4a89c97f。

## できなかったこと・答え待ち
- EasyFi の借り手の一覧：依頼は 120 区間とも読めなかった（中継に古いログが無い）。答えに入っていたのは印 4 件・借り手 1 人で、借金 0。別に公開ノードで 35 人を読み、割れている 12 人の担保に USDT・USDC の市場は無かった。
- 答え待ち：scout-pc-20261226-0021-accrue-*（74 チェーン、利息の印）、0029-tempo-feeamm-rebalance、0034-chumhum-borrowers-polygon（EasyFi と同じ理由で読めない見込み）、0041-research-ethereum-retry。
- 次の回：accrue の答えの未見の市場を tools/scout_batch_comp2pools.py に流し、借金と現金の両方が残る貸し借りを並べる。

## テスト
- 回の始めの全テスト：5,881 passed・2 skipped（終了コード 0）。道具 2 本を足した後は、その 2 本のテスト 7 本だけを流して通った（全テストは流し直していない）。
