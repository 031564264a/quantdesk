# 調査（あいかわさんの漏斗）12-18 15:25 JST（Opus・定期・PC）

入力：wiki（最終 15:04 JST）status/tx_skim.json（14:55 JST・稼ぎ手候補 300、ledger・earners に無いもの 113）・runner.scoreboard.json・llama_survey/index.json と ethereum.json・rpc_answers/index.json（15:04 JST）。
※ 前の回のまとめのファイル名は 1600 だが、実際の時刻はこの回より前（名前の付け違い）。

## 仮説
1. 前の回までの RPC 依頼の答え（4 件届いた）で、「保留」の契約に 1 取引で閉じる輪がある。
2. 14:55 の流し見の新顔に、資金のあるチェーンで輪を作る相手がいる。

## 測定
- rpc_answers（15:04）：answered_total 12・pending 6・calls_left 465。scout の答え 4 件（0600-arbitrum・0600-base・0600-optimism・0620-bsc）。
  - 受領書 31 件（arbitrum 2・base 17・bsc 12）：**全件が片側の交換**（宛先の契約が 1 種を払い別の 1 種を受け取る。相手はプール。送り主自身の ERC20 の出入りなし）。各 notes/ledger/<chain>-<送り主>.md に tx・ブロック・関数・ガスを 1 行ずつ追記。
  - 0620-bsc の 7 件は `budget_exhausted`（サーバーの RPC の予算切れ）で答え無し。
  - 0600-optimism は 835,828 バイトで上限超え。読めた 0x860481e3 のコード＝slot0 を読んで 1 つの v3 プールに swap を 1 回出す指値売買（片側）。ログを外して `scout-20261218-1515-optimism-retry` で出し直し。
- u_earner_verify：totals.errors 566・latest checked 0（14:45 の回から同じ）。**まだ動いていない**。
- DefiLlama：protocol_rows 240／1,770（前 180）・protocols_with_candidates 30（前 26）・chains_done_this_round 0／374・tvl_share_done 0.0・current Ethereum。

## 結論
- 仮説 1：**否定（測った値）**。Base 0x4ad1c69a・0x0d596a6e、公開の入口 0x278d858f・0x29be31e7・0xa24cef07、BSC の 0x1482dc44・0xe7595821・0x6f99c5ed・0x1ef25b4b・0xeed871d3 は片側の交換。Optimism 0x860481e3 はコードで片側と分かった。
- 仮説 2：**ほぼ否定（推定）**。新顔 45 者はほとんど BSC（資金なし）の入口利用者の型。

## 仕分け（この回 45 件・累計 325 件）
- まねない 37：公開の入口 0x278d858f の利用者 9（bsc 7・ethereum 2）、SwapRouter02 の利用者 1、BSC の 0x753dffd7・0x47f47288・0xf09bef60 の利用者 13、**BSC の新しい契約 0x1e129f94 を 10 者が呼ぶ型**（当たり約 0.5＝売り買いの交互）10、0xce55e2e5・0xdc60c88b の利用者 3、ethereum 0xe1a56ea7。
- 保留 8：bsc 0xa3058e86（0x0f694d8f）・0x66fd271f（0x14669d5e）・0xb32e38df（0xa2349c76）、ethereum 0xd2700e7b・0xd6f4567b（0x51c72848、推定各 +850〜950 ドル／7 日）・0xbeef9082（0xbee3211a、運営の係の疑い）・0xeefc3ae6（0x1a6a47f4）・0x8a0ad024（0xfbe0c77e）。

## DefiLlama（3b）：新しい候補 6 件（すべて Ethereum）
- 取れない 6：inverse-finance-firm（預け入れ・Safe・係）、aura（送金・ガス負け）、ekubo（CoW ソルバー・片側）、gondi-v3（自分の元手の貸し借り）、clever・dforce-lending（取り分 1〜2 ドル）。notes/protocols/ethereum-<slug>.md。
- 気づき：**0x1d042c727d3f0b228a7438378e531773d1d8e353 → 自前の契約 0xb4ef300b** が clever・dforce・mStable CDP・Chamber の候補に共通して出る＝プロトコルに関係しない汎用の裁定 bot。1 回 1〜2 ドル・Ethereum のみ。

## RPC の依頼（次の回に答えを読む）
- `scout-20261218-1515-optimism-retry`：受領書 10 件・コード 2 件（ログなし）。
- `scout-20261218-1520-bsc`：受領書 4 件・コード 3 件。
- `scout-20261218-1520-ethereum`：受領書 4 件・コード 2 件。
- 予算切れを避けて 1 依頼 10 件前後に絞った。

## 次に作る上位 5（変更なし。輪の証拠がこの回も 0 件）
1. Base Aave v3／Seamless の遅い清算 — 本番 liq_flash_l2 あり。取り手は未確認。
2. fb_arb_cycle_base_8a7c に ALTBC 型プールの Swap を足す。
3. Ink 0xb143f6ca — 受領書待ち（scout-20261218-1600-deep-ink）。Ink は limits.yaml にある。
4. Base Morpho の直接清算 — 本番 liq_morpho_base あり。
5. Optimism 0x6788f8c9・0xd0e32816 — 出し直しの答え待ち（0x860481e3 は片側と分かったので外した）。

## 台帳・採点への提案（コードは触っていない）
1. 流し見（tx_skim）の earners は「片側の売買を DefiLlama 値の差で利益と数える」ため、受領書 50 件超で輪は 0 件。**宛先の契約の ERC20 の出入りが「1 種払い・別の 1 種受け取り」の取引は earners から外す**（tools/ 側の変更。meta／研究役へ）。
2. RPC の依頼の予算（budget_exhausted）：0620-bsc で 7 件欠けた。1 回の同期の予算と、依頼ごとの割り当てを meta が見る。
3. u_earner_verify が errors 566・checked 0 のまま（再掲）→ meta／live-ops。
