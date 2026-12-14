# ds_copy_call_bsc（DeepSeek 作り手、2026-12-14 18:12 JST、fix_unit）

## なぜ
判定役の最優先指示（ds_copy_call_bsc が txs_checked 0 のまま）に沿って、BSC の稼ぎ手 0x0a0f9f7b が繰り返す selector 0x0dac3134 の呼び出しを拾う copy-call を、走査の可視化・固定対照・再現と先着の分離で作り直す。既存の ds_ 単位の修正であり 0→1 ではない。

## まねる相手（根拠）
notes/earners/bsc-0x0a0f9f7b.md：送信者 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126、呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2、selector 0x0dac3134（24h 4 回・推定 4.98 ドル・平均ガス 0.0034 ドル）。証拠取引 0xe6d8ba1c… と 0xd53dd470… を固定対照に使う。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "head": 139271645, "scan": {"from": 139271586, "to": 139271645, "requested": 60, "ok": 60, "failed": 0, "txs_inspected": 5708, "matched": 108, "sec": 25.08}, "controls": [{"tx": "0xe6d8ba1c2637a826b8d6e12ab27a7b4482820bd68527b573c5af769d43a49838", "step_tx": "ok", "step_receipt": "ok", "step_priced": "ok", "net_usd": -0.003147, "replay": "lost", "two_sided": false, "sender": "0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126", "select

```

# ds_copy_call_bsc の修正（2026-12-14 18:15 JST）

## 何が問題だったか
判定役の指摘：ds_copy_call_bsc は txs_checked 0・opportunities 0 のまま。前回の scanned_blocks は約 1,326 ブロック幅なのに 0.21 秒で終わり、実際にブロックを走査していない疑い。原因（ブロック取得失敗／対象への送信ゼロ／selector 不一致）が切り分けられていなかった。

## まねる相手（根拠）
- notes/earners/bsc-0x0a0f9f7b.md
- 送信者 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126
- 呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2、selector 0x0dac3134
- 24h 4 回、推定 4.98 ドル、平均ガス 0.0034 ドル

## 修正内容
1. 走査の可視化：直近 60 ブロックを full tx で取得し、requested/ok/failed/txs_inspected/matched を毎回記録。42 秒で打ち切り（60 秒制限対策）。
2. 固定対照：証拠 2 取引（0xe6d8ba1c…・0xd53dd470…）を毎回 tx→receipt→価格→再現 の段階で評価（step_tx / step_receipt / step_priced / replay）。経路が通っているかを毎回確かめる。
3. 再現と先着の分離：replay=won（まだ成立）と、実際の先着（race）を分ける。自分の送信はしないので race は unknown、detect_block のみ記録。
4. 評価の厳格化：両側（支払い＋受取）かつ純増>0 かつ won のときだけ機会。片側入金・無料受取は機会にしない。

## 測定方法
- 純益 = 元送信者の両側 ERC20 純増（llama 実価格・小数桁。confidence 低は使わない方針）−ネイティブ支払い−実測ガス（gasUsed×effectiveGasPrice×BNB 価格）。
- 再現は同じ calldata を from=元送信者 で latest に eth_call。revert なら lost。

## 変更前後の比べる指標
- txs_inspected：0 → >0（走査が動く）
- controls_evaluated_ok：0 → 2（段階評価が通る）
- scan.failed / scan.requested：<0.2
- opportunities / est_net_usd：earner は 24h 4 回の低頻度なので当面 0 でも、固定対照で経路が通れば次の実機会を拾える

## 結論の見込み
- 対照 2 取引は既に裁定が消えているので replay=lost が期待値（パイプラインの疎通確認）。
- 実機会は 60 ブロック窓のサンプリング（300 秒あたり約 100 ブロック中 60）で取りこぼす可能性。won が出るか数日見る。
