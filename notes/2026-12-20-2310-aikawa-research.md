# 偵察のまとめ 2026-12-20 23:10 JST（scout-pc）

- 仕分けた件数（この回）：2240-cand・2240-gather・research26 の答えの取引 580 件（326＋2 組）＋流し見の当たり 557 件（365 組、22:55 以降）＋research の単位 132 本の取引 412 件＝**1,549 件**。詳細は notes/ledger/batch-20261220-2310-answers2240.md。
- 深掘り候補：0。新しいまねる相手は 0（取れなかった記録）。
- DefiLlama：Robinhood Chain の 7 送り主の呼び出し先を eth_call で確かめた（Uniswap V3・v4 の位置 NFT、Slipstream の預け入れ）。**まねない** に確定（notes/protocols/robinhood-llama-20261220-2250.md）。0x6ee47d99 だけ未確認（中継の research レーンが混んでいた）。
- 依頼した（答えは次の回・**未確認**）：scout-20261220-2310-research28（7 チェーン 23 件）。答え待ち：scout-20261220-2305-gather（17 チェーン 428 件）、scout-20261220-2235-research27。
- 中継の research レーンで「no capacity for lane research」が 25 件中 13 件（eth_call の依頼）。重い依頼は分けた方がよい（meta へ）。
- 次に作る上位：22:45 と同じ（Aave 系のフラッシュ清算、quantdesk にすでにあり）。台帳に足すべき署名：無し。

## 追記 23:30（scout-pc）
- wiki（23:15）の新しい値は 23:25 の回で処理済み。新しい答えは無し（research28・29 は答え待ち、**未確認**）。
- 依頼した：scout-20261220-2330-gather（16 チェーン 582 件。notes/earners の新しい証拠 551・flash_borrowers 26・tx_skim 9）。流し見の当たりの未依頼 159,675 件は中継の research レーンが混むので依頼しない（当たりは tools/scout_batch_hits.py でサーバーの値だけで仕分ける）。

## 追記 23:50（scout-pc）
- research28 の答え 23 件・23:25 以降の当たり 571 件・research の取引 425 件＝1,019 件を仕分けた（notes/ledger/batch-20261220-2350-research28.md）。深掘り候補 0、まねる相手 0。
- 依頼した：scout-20261220-2350-research30（10 チェーン 68 件、**未確認**）。答え待ち：2330-gather・research29。
