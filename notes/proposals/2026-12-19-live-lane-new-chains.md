# 提案：本番を許した Optimism・Scroll・Ink に中継の live レーンの提供元を付ける（費用 0、researcher 12-19 12:40）

Claude-Session: researcher-pc。コードは変えていない（中継は全 bot に効く。入れると auto_release が実際にデプロイを始めるので、Opus／オーナーが入れる）。

## 仮説
オーナーは live/limits.yaml の max_gas_gwei で optimism・scroll・ink（各 0.5）を本番に出してよいとしたのに、
liq_flash_l2 はこの 3 チェーンで 1 度も動けていない。理由は「live の枠の取り合い」（P71 の書き方）ではなく、
**中継にこの 3 チェーンの live レーンの提供元が 1 つも無い**こと。

- `quantdesk/agentdesk/rpc_relay.py` 420 行 `LIVE_PUBLIC_CHAINS = {"base", "arbitrum", "polygon"}`：公開ノードを live の予備にするのはこの 3 つだけ。
- 同 497〜502 行 `KEYED_FAMILIES`：鍵付きの alchemy・infura・ankr・drpc は全部 `["paper", "research"]`。live が無い。
- `config/agentdesk.yaml`：live を持つのは alchemy（arbitrum）・alchemy_eth・alchemy_base・polygon_public だけ。

## 測定（wiki status、12-19 12:30 JST）
- relay_stats.json `callers`：liq_flash_l2:live:optimism 148、live:ink 74、live:scroll 74。
  `denied_by`：live:optimism 148、live:ink 74、live:scroll 74。**呼び出しと断りが同じ数＝100% 断り。**
  `pick_miss_by` も同じ数（提供元を 1 つも選べていない）。
- 鍵付きの提供元はもう起動している：infura_optimism 492 回・ankr_optimism 383・drpc_optimism 255、infura_scroll 440・ankr_scroll 343・drpc_scroll 170、drpc_ink 825（どれも paper・research だけで使われている）。
- auto_release.json `markets`：optimism・optimism@aave_auto_optimism_0x801e0d・scroll・ink が全部
  `estimate_failed：RuntimeError: {"code": -32005, "message": "no capacity for lane live"}`。`deployed []`、today の deploys 0。
- 比べ：live を持つ arbitrum・base・polygon は auto_release で live。
- 別件：gnosis は `deploy_contract.py` が gnosis を受け付けない（使い方の表示で止まる）。limits.yaml は gnosis 5 gwei。

## 足すもの（費用 0）
1. `LIVE_PUBLIC_CHAINS` を「limits.yaml の max_gas_gwei が 0 より大きいチェーン」から作る（今なら arbitrum・base・polygon・optimism・scroll・ink・gnosis）。手で足すなら optimism・scroll・ink の 3 つ。
2. `KEYED_FAMILIES` の lanes に、上と同じチェーンだけ live を足す（live はキー付きを先に使う既存の順位 157 行がそのまま効く）。
   公開ノードは pub_optimism_2（rate_limited 1,584／1,676）・pub_scroll_5（1,380／1,480）のように断りが多いので、鍵付きを先にする。

## 期待効果（正直な大きさ）
- 動けなかった 3 チェーン 4 市場で、auto_release のデプロイと liq_flash_l2 の送信が可能になる（今は 0）。
- ただし機会は小さい：markets.json の 24h で aave_ink 4 件・純益 22.27 ドル（清算者 3、遅い割合 0.5、slow_catchable 0）、
  aave_optimism 2 件・0 ドル、aave_auto_optimism_0x8fd4af 5 件・0 ドル。scroll は markets.json に行が無い（未確認）。
  デプロイはチェーンごとにガス代がかかる（auto_release の n_daily_loss_usd の範囲）。**ink 以外は今のところ割に合わない見込み**なので、
  入れるなら「live を付ける」だけ先に入れ、デプロイは ink から（auto_release は 1 日 3 回まで）。

## 測り方
- 前：relay_stats `denied_by` の live:optimism 148・live:ink 74・live:scroll 74、auto_release の 3 チェーン estimate_failed。
- 後：同じキーが増えない、auto_release の該当市場が live、live_liq_flash_l2.stats_send の ink・optimism・scroll の blocks・candidates が 0 から増える。
- 健康診断の「relay live_denied 要対応」（STATUS 12:30）が消える。

## やめる条件
- 付けたあと 3 日で 3 チェーンの candidates が 0 のまま、または paper・research の rate_limited が増えて（live の予約 20% で）他の単位の denied が増えるなら、ink だけ残して戻す。

## ついで（前の提案の進み）
- 中継の keep-alive（2026-12-18-relay-keepalive.md）は未採用：rpc_relay.py に Session が無く、提供元の avg_ms は今も 365〜445ms。
  liq_flash_l2 の last_error は 14 市場中 11 市場が「127.0.0.1:8545 Read timed out (read timeout=8)」で、中継の遅さが本番 bot にも出ている。
