# 調査（あいかわさんの漏斗）12-18 16:40 JST（Opus・定期・PC）

入力：wiki status/rpc_answers/index.json（15:19 JST）・event_ledger.json（15:08 JST、flash_borrowers の台帳に無いもの 353）・llama_survey/ethereum.json と index.json・runner.scoreboard.json。

## 仮説
1. 06:30 に依頼した Base・Arbitrum のフラッシュの借り手の受領書（scout-20261218-0630-flash-{base,arbitrum}、15:18 に答え）に、1 回 1 ドル以上を 1 取引で取る相手がいる。
2. DefiLlama の Ethereum の候補が 26 → 36 に増えた分に、取り手のあるプロトコルがある。

## 測定（受領書＝測った値。ETH 3,000 ドル・BTC 10 万ドルは仮の換算値）
- Base：答え 50 件中 **16 件だけ読めた・34 件は budget_exhausted**（サーバーの 1 回の呼び出し枠切れ）。読めた 16 件はすべて成否 1、Morpho のフラッシュで 2〜3 プールを回る輪の裁定。ガス込みの純益は −0.03〜+0.07 ドル／回（中央値 約 +0.005 ドル）。赤字 5 件。取り分は借り手自身か、別の受け取り口（0xa2162c84・0x9bcb54b0・0x6c2562f8・0xc71a4031・0x8b1916d4）へ送る。
  - 本番に一番近い fb_arb_cycle_base_8a7c のまね元 0x8a7c2f01（24 時間 2,311 回）の受領書：取り分 USDC +0.009655・ガス 0.0091 ドル＝**1 回の純益はほぼ 0**（tx 0xf92d1a3a…、ブロック 71907733）。
- Arbitrum：5 件中 4 件が借り手に当たった。最大は 0x0bdca859（USDC 2,500 で 0x2f2a2543 を 2 か所で売り買い、受け取り口 0x3ff2b529 に +0.6156 USDC・ガス 0.317 ドル＝**+0.30 ドル**、tx 0xc20a9648…、ブロック 534303622）。ほかは +0.01〜0.02 ドルか利用者の建玉操作（0xf81ab175＝コラテラルスワップ）。
- DefiLlama：index protocols_with_candidates 36（16:00 の 26 から +10）、protocol_rows 300／1,770、chains_done_this_round 0／374、tvl_share_done 0.0。新しい 10 件中 Fluid・Derive は 14:30 に読み済み、Chamber は mStable（15:40 に読み済み）。

## 結論
- 仮説 1：**否定（読めた 20 者）**。Base・Arbitrum のフラッシュの輪は 1 回 1 セント前後の回数勝負で、まね元 0x8a7c2f01 自身も 1 回ほぼ 0。新しい単位は作らない。保留 2（base 0x90c342d1＝かごトークン 0x4da9a0f3 の発行と売値の差で +0.07 ドル、arbitrum 0x0bdca859＝+0.30 ドル）は相手のトークン・プールの正体を RPC で確かめる。
- 仮説 2：**6 件中 3 件 取れない（Universal Router の利用者・LP の持ち主の回収）、3 件 未確認（Symbiosis・Kipseli・dEURO）**。Kipseli の 0x777cc339 の WETH +1.98 は片側の疑い。いずれも Ethereum＝本番不可。

## 仕分け（この回 台帳 20 件・累計 345 件）
- まねない 18：base 0x8a7c2f01（既存の単位あり）・0xdaeeea1c・0x00000000（0x0000000000b61d13）・0x66159871・0xfe919a08・0x15b08d00・0x48a3dcb6・0x55a2ec9a・0x341e2551・0x1ce6e56f・0x795b67de・0xf678ecda・0xbd4c0d2c・0xf110d475・0x032ad480、arbitrum 0xede356e2・0xf81ab175・0x3a9813d8
- 保留 2：base 0x90c342d1、arbitrum 0x0bdca859
- DefiLlama：notes/protocols/ethereum-{symbiosis,kipseli,decentralized-euro,tokenworks,saffron-finance,opyn}.md（Ethereum の候補のある 36 件中 34 件を読んだ）

## RPC の依頼（次の回に答えを読む）
- `scout-20261218-1630-flash-base-rest{1,2}`：枠切れだった Base の 34 件のやり直し（17 件ずつ）。
- `scout-20261218-1630-deep-base-0x90c342d1`・`scout-20261218-1630-deep-arbitrum-0x0bdca859`：保留 2 者の相手のコード・symbol・name・token0/1・factory。
- `scout-20261218-1640-llama-eth-new`：Symbiosis・Kipseli・dEURO の送り主のトークンの出入りのログ（取引ハッシュを得る）と呼び出し先のコード。
- 前の回の `scout-20261218-1600-deep-{ink,unichain,morph,manta}`・`1500-{bsc,ethereum,fraxtal}`・`0630-flash-optimism` は 15:19 の時点で pending（答えなし）。

## 次に作る上位 5（16:00 から 1 つ入れ替え）
1. Base Aave v3／Seamless の遅い清算 — 本番 liq_flash_l2 あり。借り手 0 人の理由は pc-20261218-1520-seamless-borrowers-base の答え待ち。
2. **arbitrum 0x0bdca859 の 2 か所の値段差（新・保留）** — Arbitrum は資金あり。USDC 2,500 のフラッシュで 1 取引で閉じる（受領書で確認済み）。トークン 0x2f2a2543 とプールが DEX で売れるかを確かめてから。
3. Ink 0xb143f6ca — 受領書待ち（scout-20261218-1600-deep-ink）。
4. Base Morpho の直接清算 — 本番 liq_morpho_base あり。
5. Optimism 0x860481e3（4 者）— 受領書待ち。
- 外したもの：fb_arb_cycle_base_8a7c に ALTBC 型プールを足す案 → まね元 0x8a7c2f01 の受領書で 1 回の純益がほぼ 0 と分かったので順位を下げる（作り手・判定役は fb_arb_cycle_base_8a7c の paper の数字で続けるか決める）。

## 台帳・採点への提案（コードは触っていない）
1. tools/rpc_requests.py の 1 依頼の呼び出し枠：50 件の txs のうち 16 件で budget_exhausted（calls_left 447 のとき）。依頼は 20 件ずつに分ける（この回のやり直しは 17 件ずつに分けた）。
2. u_earner_verify の latest は checked 0 のまま（累計 2,904・plausible 649）→ meta／live-ops（再掲）。
3. 台帳の flash_borrowers に「受け取り口（利益の送り先）」の列を足すと、輪の裁定の純益が読める（今は借り手自身の出入りだけでは 0 に見えるものが 7/20）。
