# 調査（あいかわさんの漏斗）12-18 16:00 JST（Opus・定期・PC）

入力：wiki status/tx_skim.json（14:43 JST・稼ぎ手候補 300、うち台帳に無いもの 182）・event_ledger.json（flash_borrowers の台帳に無いもの 358・top 504）・runner.scoreboard.json（14:45 JST、u_earner_verify の累計判定 verdicts）・llama_survey/index.json・rpc_answers/index.json（14:45 JST）。

## 仮説
1. 台帳に無い稼ぎ手候補のうち、u_earner_verify が受領書で plausible と判定したもの（21 者）に、資金のあるチェーンで 1 取引で閉じる形がある。
2. 前の回の RPC 依頼の答えでノートを確かめ直せる。

## 測定（読んだ数字だけ。測った数字はこの回なし）
- rpc_answers：answered_total 5・pending 0（14:45 JST）。scout の依頼（0600・0620・0630・1500 の計 10 件）はまだ答えが無い＝**確かめ直しなし**。wiki の最終更新 14:45 JST。
- 台帳に無い 182 者の u_earner_verify 判定：plausible 21・その他は判定済み（no_profit／one_sided など）か未判定。未判定のうち BSC と公開の入口 0x278d858f を除くと約 50 者。
- u_earner_verify latest：checked 0・errors 565（14:45、15:00 の回から変わらず）。累計 2,881（plausible 635）。
- DefiLlama：protocol_rows 180／1,770・protocols_with_candidates 26・chains_done_this_round 0／374・tvl_share_done 0.0（15:00 の回から変わらず。26 件は 14:30・15:00・15:40 の回で読み済み＝この回の新しい対象なし）。

## 結論
- 仮説 1：**ほぼ否定（受領書の 1 件ごとの数字は未確認）**。21 者中 まねない 17（公開の入口・ルーターの利用者 7、取り分 1 ドル未満 7、BSC の入口利用者の型 3）、保留 4。plausible は「売り買いの値段差を DefiLlama 値で利益と数える」ので片側の売買でも立つ（15:00 の回の 21 者中 19 者が閉じていなかったのと同じ）。
- 保留 4 のうち資金のあるチェーンは **Ink 0xb143f6ca（Ink は limits.yaml にある）** だけ。Unichain 0x2ab62fc2（1 日 1,464 回のブリッジ資産の取引）は回数で目立つが Unichain は limits.yaml に無い。
- 仮説 2：**答え待ち**。

## 仕分け（この回 21 件・累計 280 件）
- まねない 17：bsc 0x0a0f9f7b（0x278d858f）・0x933d6342・0xf906bb98（0x753dffd7）・0x2cdc56c6（0x47f47288）・0xd3b9ed67（0xf09bef60）、avalanche 0x3ff12473・0x2e923bf5（0x278d858f、推定もマイナス）・0x26384954（0.16 ドル。Optimism の同じアドレスは no_profit）、ethereum 0x8bb88a3e（Universal Router）・0xc0ffeeba（Aave 清算 0.003 ドル）、mantle 0x655cdce9（片側）、sonic 0x0bf708b9・0x5541b7d1・0x86de987c、linea 0x9452ed6d、hemi 0xae75b438、manta 0x68298bf5
- 保留 4：ink 0xb143f6ca、unichain 0x2ab62fc2、morph 0xc683fea8（1 回 199.7 ドル・ガス 0＝外れ値の疑い）、manta 0x3028b250（exactInputSingle 1 回＝片側の疑い）
- 受領書の確認に回した（ledger は作らない。06:30 の決まり）：notes/earners/ に 14 者 — ink 0x4cd934be、gnosis 0xafa3a573・0xd6c3b88b、ethereum 0x004b3821・0x001b909a・0xc68d3ba6・0xe75ed6f4・0xb2e3978d・0x0b62d75a（0xfbe0c77e の 10 者の代表）・0x88937dc6（0xeff6cb8b）・0x15ddce89、katana 0x15ddce89（同じアドレス）、celo 0xa52e0106、plasma 0x95a0c410。次の u_earner_verify の回から自動で読まれる。

## RPC の依頼（次の回に答えを読む）
- `scout-20261218-1600-deep-{ink,unichain,morph,manta}`：保留 4 者の証拠の受領書・呼び出し先の eth_getCode・debug_traceTransaction（callTracer）。

## 次に作る上位 5（15:00 から 1 つ入れ替え）
1. Base Aave v3／Seamless の遅い清算 — 取り手が未確認。本番 liq_flash_l2 あり。
2. fb_arb_cycle_base_8a7c に ALTBC 型プールの Swap を足す — 片側の送り主が続く。
3. Optimism 0x860481e3（4 者）— 受領書待ち（scout-20261218-0600-optimism）。
4. **Ink 0xb143f6ca（新）** — Ink は limits.yaml にある。受領書で輪なら Ink の裁定の単位。quantdesk に Ink の単位は未確認。
5. Base Morpho の直接清算 — 本番 liq_morpho_base あり。

## 台帳・採点への提案（コードは触っていない）
1. u_earner_verify が 14:45 も checked 0・errors 565（再掲）→ meta／live-ops。
2. scout の RPC 依頼 10 件は 14:45 の同期より後に push されたので未回答は当然。ただし wiki が 14:45 から更新されていない（16:00 の時点）ので、次の回も答えが無ければ meta が qd-sync を見る。
3. u_earner_verify の latest に 1 件ごとの tx・純益を残す（今は累計の判定だけで、plausible の中身が読めない）。
