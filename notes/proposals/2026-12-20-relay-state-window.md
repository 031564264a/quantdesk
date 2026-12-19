# 提案：中継が blockvectra の「-32011 state_window」を別の提供元へ回さず返している（費用 0、researcher 12-20 07:45）

Claude-Session: researcher-pc。コードは変えていない（中継は全 bot に効く。直すのは Opus／メタ／paper-judge。402 のとき（790175964）と同じ 1 行の足し算）。
前提：[infura-402-and-live-polygon](2026-12-20-infura-402-and-live-polygon.md)（402 は 07:00 に paper-judge が採用済み）、[relay-method-not-supported](2026-12-19-relay-method-not-supported.md)。

## 仮説
提供元の一つ（文面に blockvectra.com、relay_stats の名前では pub_* のどれか＝未特定）が、少し前のブロックの eth_getLogs を
`{"code": -32011, "message": "state_window; see https://blockvectra.com/go/state_window?chain=<chain>_mainnet", "data": {"reason": "state_window"}}` で断る。
`quantdesk/agentdesk/rpc_relay.py` では -32011 は `(429, -32005)`・`REQUEST_SHAPE_CODES {-32701, 413}`・`PLAN_CODES` のどれにも無く、
文面の「state_window」は `REQUEST_SHAPE_ERR` の `state (?:is )?not available|pruned`（下線つきに当たらない）にも `PLAN_ERR` にも当たらない →
err 付きの結果がそのまま呼び出し元へ返り、**同じチェーンに過去のログを出せる提供元（drpc_*・ankr_*・alchemy_* など）があっても使われない**。

## 測定（wiki status/、12-20 07:30 JST 版。サーバーが中継の RPC で取った値）
| 出典 | state_window で失敗した割合 |
|---|---|
| status/scout_tx_hits/scan-2026-12-20.jsonl（9,420 行） | linea 110/178（62%）・avalanche 98/178（55%）・polygon 79/178（44%）・scroll 51/178（29%）。前日 scan-2026-12-19 は文字列 3,024 回 |
| status/tx_skim.json | scroll の last_err が state_window、coverage 0.207（skipped 56,093） |
| status/runner_ds.scoreboard.json | fb_liq_aave2_poly_3f4a・cx_base_bridged_usdc_liq・cx_base_cbeth_reversal_window・cx_morpho_base_single_pool の tail に出る |
| status/rpc_answers/researcher-20261220-0640-aave3-liq-polygon.json（06:45、research レーン） | Polygon Aave v3 Pool の LiquidationCall 23 本（2,000 ブロックずつ）のうち **state_window 7・402 3・範囲の外 1 で失敗**、成功 12 本 |
- 単位の側で避けている例が既にある（bots/fb_liq_silo1_arb/unit.py 184 行・bots/fb_liq_surge_arb/unit.py 204 行）。bot ごとの回避は「共通ライブラリを持たない」の決まりのもとで数が増えるだけなので、中継で 1 回直すのが筋。

## 提案（費用 0）
- `REQUEST_SHAPE_ERR` に `state_window` を足す（その要求だけ別の提供元へ回す。提供元ごとは外さない。過去の状態を持たない提供元でも新しいブロックは読めるため）。
- 測り方：入れる前後 24 時間で、scout_tx_hits の state_window 行の数（今日 07:30 まで 338／9,420）、tx_skim の scroll の coverage（0.207）、
  relay_stats の各提供元の `request_shape` の増え方、fb_liq_aave2_poly_3f4a の rpc_denied。
- やめる条件：回した先の提供元も同じ範囲で全部断り、state_window の行が減らない（そのときは「どこも持っていない」なので bot 側で遡る幅を縮める）。

## ついでに分かったこと（前の回の依頼の答え）
- **Polygon Aave v3 の清算**（上の依頼、99,296,000〜99,341,999 のうち成功した 12 本＝24,000 ブロック・約 13 時間）：LiquidationCall **0 件**。
  06:40 の「live:polygon の断り（no capacity）は直す価値が小さい」を補強する（残り 11 本は未確認。state_window が直ったら同じ依頼を出し直す）。
- **Base の清算 0x0cd1c1022c89a1598f8ec9bd25660e0a32d3688ce21722f02633546f2d56c2a6（ブロック 72,250,601、idx 2）のきっかけ**
  （status/rpc_answers/pc-20261220-0600-base-trigger.json、05:45）：前の 50 ブロック（約 10 秒）に Chainlink OCR の NewTransmission／AnswerUpdated が
  **26 の集約器で約 30 回**。最後は 72,250,599（2 ブロック＝0.4 秒前、集約器 0xafcb26e867deb777b3b0b6d0126bcdd1a477356f、idx 82）。
  その清算の担保・借入の値段の集約器がどれかは未確認（清算のログの資産と集約器の対応を引いていない）。
  0.4 秒前の更新がきっかけなら、[priority-fee-bid](2026-12-20-priority-fee-bid.md) の「並ぶ順の競り」と合わせて、
  Base で勝つには「値段の更新の取引を見てから 2 ブロック以内に、前の方に並ぶ」必要がある。速さを買う有料 RPC より、優先手数料の上限（limits.yaml、オーナー）が先。
