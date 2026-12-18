# 調査（あいかわさんの漏斗）12-18 16:01 JST（Opus・定期・PC）

入力：wiki status/rpc_answers/（15:46〜15:48 JST の答え 4 件）・event_ledger.json（15:31 JST）・tx_skim.json（15:37 JST）・llama_survey/index.json。

## 仮説
1. 保留 3 者（Unichain 0x2ab62fc2・Base 0x90c342d1・Arbitrum 0x0bdca859）は相手の正体が分かれば、まねるか決まる。
2. 枠切れだった Base のフラッシュの借り手の受領書（rest1、17 件）に 1 回 1 ドル以上の相手がいる。

## 測定（受領書・eth_call＝測った値。ETH は tx 0xfaef4dea… の約定から約 1,459 USDC の仮の換算）
- Unichain 0x2ab62fc2（scout-20261218-1600-deep-unichain）：v3 のプール 0x5d3e7f5d の値段を読み、Uniswap v4 の PoolManager で USDC 6.08 → 0x15d0e0c5 を片側に買うだけ（tx 0x9b68f0c8…、ブロック 66574608）。
- Base 0x90c342d1（1630-deep-base）：籠 0x4da9a0f3＝LCAP「CF Large Cap Index」、売り先 LCAP/eUSD（Curve 型、factory 0xc9fe0c63）、eUSD/USDC は Aerodrome の安定プール 0x7a034374。1 回 +0.068 ドル・ガス 213 万。
- Arbitrum 0x0bdca859（1630-deep-arbitrum）：0x2f2a2543＝WBTC。売り買いの 2 か所 0x3496078b（「RF-NFUN-01」で知らない関数を拒む・EIP-712・役割管理）と 0xea8c5250 はどちらもプールではない。受け取り口 0x3ff2b529 は EOA。
- Base の借り手 rest1：17 件中 11 件読めた・6 件は budget_exhausted。
  - **0xf89bf9fd：1 取引 +15.63 USDC**（tx 0xfaef4dea…、ブロック 71795782。0x25a4d820 から WETH 30.12 をちょうど 43,937.5 USDC で買い、0x5520385b で 43,953.13 USDC に売る。受け取り口 0xe6dd0660＝Arbitrum の thin-pool backrun の送り主と同じアドレス）。台帳では 36 回・活動 1 日・24 時間 0 回。
  - 運用者 0x288c549f（借り手 0xaa6ed56d・0x697f38e9、受け取り口 0xc5e23ae9）：+0.074 ドルと +1.19 ドル。推定 約 2 ドル／日。
  - ほか 8 者：−4.9〜+0.29 ドル（1 セント未満が 5）。

## 結論
- 仮説 1：**3 者とも決着**。Unichain 0x2ab62fc2・Base 0x90c342d1 は まねない。Arbitrum 0x0bdca859 は相手が署名付きの注文の決済の疑い（誰でも取れるか未確認）で保留のまま、trace を依頼。
- 仮説 2：**一部肯定**。11 者中 1 者（0xf89bf9fd）が 1 回 +15.6 ドル。ただし今は止まっている。ほかは 1 回 1 ドル未満の回数勝負（既存の fb_arb_cycle_base_8a7c と同型）。

## 仕分け（この回 台帳 35 件・累計 432 件）
- Base のフラッシュの借り手 11：深掘り 1（0xf89bf9fd）・保留 2（0x1942aecf・0x697f38e9）・まねない 8
- 流し見の earners の上位 24（台帳に無い 115 者のうち推定利益の大きい順）：まねない 11（同じ呼び先 0x47f47288・0x278d858f・0xeed871d3・0xeff6cb8b・0xf09bef60 の既存の判定を引き継ぐ）・保留 13（Ethereum 8＝本番不可、BSC 3・Avalanche 1・Unichain 1＝limits.yaml に無い）
- 確定 3：unichain-0x2ab62fc2・base-0x90c342d1（まねない）、arbitrum-0x0bdca859（保留）
- 稼ぎ手ノート：notes/earners/base-0xf89bf9fd.md（u_earner_verify 用）・notes/earners/2026-12-18-base-0x288c549f.md
- DefiLlama：index は 15:2x のまま（protocols_with_candidates 36・protocol_rows 300／1,770・chains_done_this_round 0／374・tvl_share_done 0.0）。この回は新しい候補なし。

## RPC の依頼（次の回に答えを読む）
- `scout-20261218-1557-deep-base-0xf89bf9fd`：tx 0xfaef4dea… の trace・受領書、0x25a4d820・0x5520385b の正体、0xe6dd0660 のコード。
- `scout-20261218-1557-deep-arbitrum-0x0bdca859-trace`：tx 0xc20a9648… の trace・受領書（2 か所の関数）。
- `scout-20261218-1557-flash-base-rest1b`：rest1 の枠切れ 6 件のやり直し。
- `scout-20261218-1610-skim-{bsc,avalanche,unichain}`：保留 5 者の証拠の受領書。
- 答え待ちのまま：`scout-20261218-1630-flash-base-rest2`・`1640-llama-eth-new`・前の回の `1600-flash-*`・`1610-skim-{arbitrum,gnosis,ink,scroll}`。

## 次に作る上位 5
1. Base Aave v3／Seamless の遅い清算 — 本番 liq_flash_l2 あり（368b0da7 で借り手 0 人を直した）。
2. **Base 0xf89bf9fd の「ちょうどの額の注文」と AMM の差（新）** — Base は資金あり。フラッシュで 1 取引で閉じる（受領書で確認）。換金は USDC そのまま。0x25a4d820 が誰でも取れる注文かを確かめてから。今は止まっている。
3. Arbitrum 0x0bdca859 の WBTC の 2 か所の差 — 1 回 +0.30 ドル。相手が署名付きの注文なら まねない。
4. Base Morpho の直接清算 — 本番 liq_morpho_base あり。
5. Optimism 0x860481e3（4 者）— 受領書待ち。
- 外したもの：Ink 0xb143f6ca（15:50 に まねない）。

## 台帳・採点への提案（コードは触っていない）
1. rpc_requests の 1 依頼の枠：rest1 は 17 件中 6 件が budget_exhausted（前回 50 件中 34 件）。txs は 10 件ずつに分けるのがよい（この回のやり直しは 6 件）。
2. 台帳の flash_borrowers に「受け取り口」の列（再掲）：この回の 11 件中 7 件で利益は借り手でなく別の受け取り口に残った。
