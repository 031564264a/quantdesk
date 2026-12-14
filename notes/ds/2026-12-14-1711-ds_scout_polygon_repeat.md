# ds_scout_polygon_repeat（DeepSeek 作り手、2026-12-14 17:11 JST、fix_unit）

## なぜ
判定役の指示に従い、ds_scout_polygon_repeat の固定対照と段階別の成功数を実装する。既知の稼ぎ手 polygon-0xafd2e429 の手口を正しく測るため。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md、0xafd2e429262bc62dbecd7f497a003944533383fc、0x25a4b842cb200e9148ff5a11babf80488c8d8b07 の selector 0xd9f0f7f5（証拠取引 0x970750fa...）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "latest": {"head": 99020235, "from_block": 99020205, "span": 30, "blocks_ok": 31, "blocks_fail": 0, "txs_seen": 1987, "target_calls": 0, "control": {"ok": 3, "mismatch": 0, "fail": 0, "details": [{"tx": "0x4f95755d02548ae03cd5cb26e2116a3f6a848a3759ffe90beb79daf071ae1719", "from": "0xafd2e429262bc62dbecd7f497a003944533383fc", "to": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "selector": "0xd9f0f7f5", "net_usd": 0.6715764611238

```

# ds_scout_polygon_repeat 修正（2026-12-14）

## 仮説
polygon の稼ぎ手 0xafd2e429... は 0x25a4... の selector 0xd9f0f7f5 を繰り返し呼んでいる。既知の証拠取引を固定対照にして、本人・呼び出し先・selector の一致、Transfer の取得、receipt 評価の各段階を分けて数えれば、自然発生の機会を正しく測れる。

## 測定方法
- 固定対照: 証拠取引 3 件（0x4f9575..., 0x970750..., 0xa845cc...）を毎回調べ、from=TARGET, to=CONTRACT, selector=0xd9f0f7f5, receipt の ok/mismatch/fail を出す。
- 自然発生: 直近 30 ブロックのフルブロックを取り、from=TARGET, to=CONTRACT, selector 一致の取引だけを target_calls とする。固定対照は機会に含めない。
- 各取引: receipt の Transfer ログから TARGET の ERC20 純増を出し、coins.llama.fi の実価格（confidence は記録）で USD 化。ガスは gasUsed×effectiveGasPrice の wei と gwei を出し、POL 実価格で USD 化。net = token_net_usd - gas_usd。
- 段階別に tx/from/to/selector/receipt/transfers/price_missing の成功・失敗を latest に残す。

## 結論の見込み
固定対照が ok=3 になれば、アドレスと selector の前提は正しい。自然発生の target_calls が 0 の間は、この稼ぎ手は今は動いていないか、走査範囲が狭い。1 件以上見つかれば、net_usd と gas_usd の実測でプラスかどうかを判断できる。

## 前後で比べる指標
- 固定対照 ok/mismatch/fail: 前（未実装）→ 後（ok=3 を目標）
- 自然発生 target_calls: 前 0 → 後 1 以上
- errors: 前 1 → 後 0〜2
- rows（target_calls）: 前 0 → 後 1 以上

