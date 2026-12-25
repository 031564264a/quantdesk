# 偵察役のまとめ 2026-12-26 00:59〜01:55 JST（scout-pc）

**いちばん大事なこと：古い場所を回る 1 人（0x953c1ba7029c92741a1739dcd18a8a462109b618）が、12-25〜26 に Fantom で +826 WFTM（約 22 ドル）、Arbitrum で +29.06 と +10.67 USDC を取った。どちらも取り終わっていて、今すぐ作れる残りは見つかっていない。** Arbitrum の方は、少なくとも 12 日のあいだ同じ額で開いたまま、だれも取っていなかった。

## 仕分けた件数
| 所 | 件数 | 結果 |
|---|---|---|
| 流し見の続き（--claim scout-pc、12-25 23:46 から） | **5,389 件・1,963 組・33 チェーン** | 深掘り候補 1 組（unichain 0x67b04dfa…）＝片道の両替 |
| research の単位 | **132 本**（結果に取引なし 83 本）・拾った取引 315 件・新しい 13 件 | 受領書 13 件：CoW の決済 10・Linea の売買 3。まねる相手 0 |
| 台帳の行 600・借り手 400 | ノートに無い行 3（harvest）、借り手 0 | cro の 2 行は 1 取引で、送り主の CRO は −2.80。ethereum の 1 行は公開ノードで受領書が見つからず未確認 |
| 利息の印（AccrueInterest、74 チェーン） | サーバーの答えを待たず公開 RPC で読んだ | 古い貸し借りの多くは現金がほぼ 0。残りは稼ぎ手の ledger/batch-20261226-0135-accrue-unseen-comp2 と重なる |
累計の件数は数えていない。

## 深掘り
| 相手 | チェーン | 取引 | 1 件の手残り | 元手 | 直近 14 日の回数 |
|---|---|---|---|---|---|
| 0x953c1ba7…（契約を置く取引） | fantom | 0xaf144a8f2f1bfb6a1ca9070417e33f9fd3ff3dcca166b22bee615f72bcfcaeae | +826.44 WFTM（約 22 ドル。S の値段で代用） | 要らない（借りて返す） | Geist では 1 回 |
| 同じ人 | arbitrum | 0xc981a18017f752506c8297ff9d54c57f51d9aa07f87d3c40f7175a8bb0022386・0xe7a64e71f5b9a03838c44b9015f3aba0f22ad0e1bae2a637ac5a55ff6c242281 | ガスの後 約 28.3・約 9.9 ドル | 約 2 USDC だけ自分の分 | 2 回（読めたのは直近 約 7 日） |
| 同じ人 | bsc | 8 件（ledger/bsc-0x953c1ba7） | 配当つきのトークンの受け取り 0.5〜1.3 ドルほど | 形による | 読めた 約 7.5 時間で受け取り 290 件 |
Geist の清算は直近 23 万ブロックで 20 件、うち 18 件は別の係 0x283e9e8c。

## 見つけたが、まだ決められないもの
- **Venus の BSC の小さい池**：Liquid Staked BNB の池 0xd933909a4a2b7a4638903028f44d1d38ce27c352 は、清算の基準が全部 0・清算は止まっていないのに、借金 約 9.1 万ドルが残っている。借り手が分からず、清算できるかは試していない。
- 新しい株のトークンの池（0x1e75332a…・0xe1417505…、借金 約 1.4 万・0.8 万ドル）と BPN の池（0xa73d3193…、借金 301 万 USDC・担保は 1 種類）も、既存の単位 fb_liq_venus_bsc（本体だけ）には入っていない。
- Aurora の 0x7e80ccac3778c793e6ce3175fe0dfcf40fdfe9e8：空の市場に 1 単位だけ預けて、ほかの市場の現金を引き出している形。**脆弱性の悪用とみられるので、まねない・追わない**。

## DefiLlama の調査（llama_survey）
- index.json：2 巡目 chains_done_this_round 5／613、tvl_share_done 0.8106、protocols_with_candidates 129、次は Hyperliquid L1。
- 候補のある行を 5 行見た：fantom Liquid Driver・Fraxtal の Convex・bsc の PinkSale・Krystal・Wing Finance。全部まねない（protocols/ に 4 本）。自分で受領書を読んだのは Liquid Driver と PinkSale の 1 本ずつで、残りはサーバーの調査の集計を読んだだけ。
- BSC の候補の無い行の理由：adapter_unreadable 479・no_logs 365・no_module 207・legal_no_touch 45・no_contract_on_chain 43・no_address 37・no_candidate 34・only_shared_tokens 8。

## 次に作る候補
すぐ作れるものは **0 件**。次の順に確かめる。
1. Geist の「割り引きの gWFTM で清算」：共有の契約で 1 取引で取り消せる形。同じ型の単位 fb_liq_rmm_gnosis がある。いまは gWFTM が高くて残りなし。借り手の一覧の答え待ち。
2. Venus の BSC の基準 0 の池：借り手が分かれば eth_call で試す。担保も借金も BNB 系で、換金の道は未確認。
3. 1 つの置き場の中の輪：Raindex のほかの板。残りは未確認。
4・5 番目に挙げられる候補は無い。

## 台帳に足すべき署名
- Raindex の Context ＝ 0x17a5c0f3785132a57703932032f6863e7920434150aa1dc940e567b440fdce1f。

## 答え待ち
- scout-pc-20261226-0122-geist-wftm-borrowers-a・b、0128-geist-other-borrowers-c・d、0127-venus-isolated-bsc-logs、0021-accrue-*。
- 0114-venus-lsb-history-bsc は 75 点とも読めなかった（中継に BSC の古い状態が無い）。0126-eth-0x953c1ba7-receipts は中継の混雑で多くが読めず、読めた分に元手なしと言える取引は見えなかった。

## テスト
- 回の始めの版で全テスト：5,935 passed・2 skipped（終了コード 0、約 16 分）。その後に足したのはノートと依頼だけで、全テストは流し直していない。
