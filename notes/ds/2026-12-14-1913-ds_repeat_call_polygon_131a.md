# ds_repeat_call_polygon_131a（DeepSeek 作り手、2026-12-14 19:13 JST、new_unit）

## なぜ
polygon の 0x131a714d は 0x25a4b842… を繰り返し呼び、u_earner_follow で plausible（価格付き 13/16・プラス率 0.846・中央値 0.0955 ドル/回・ガス 0.0034 ドル）と実測されているのに、まだまねる単位がない唯一の本物の稼ぎ手。同じ router を叩く 0xafd2 用の既存単位は観測窓に相手の取引が無く機会 0（sender_not_earner 157）で終わっているので、活動時間に合う窓と、価格不明・revert・他人の取引を検証済み純益から外す会計で作り直す。

## まねる相手（根拠）
notes/earners/polygon-0x131a714d.md（本物と確認済み／u_earner_follow の plausible: priced 13/16, positive_share 0.846, net_median 0.0955 USD, gas_avg 0.0034 USD, selectors 0xd9f0f7f5・0xd286f3cf・0x9ebea88c）／アドレス 0x131a714d9c4170a6cd94ae8ff51e8066adca81d4／呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07／証拠 tx 0x501201e96f1d670bf13d4bddd62fe6e761d62e7e7c3cd971df83bf100c2714b8, 0x8af43ffc937a7daad348eb27f78472936eca732655921a965c07b247f14775c4

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "chain": "polygon", "earner": "0x131a714d9c4170a6cd94ae8ff51e8066adca81d4", "target": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "head": 99025108, "range": [99024708, 99025108], "logs": 309, "txs_unique": 259, "txs_new": 30, "txs_checked": 0, "priced_flows": 0, "tokens_seen": 0, "native_price_usd": 0.0611934576, "selectors_seen": {}, "recent_net_usd": [], "races": [], "won": 0, "lost": 0, "unknown": 0, "speed_race": "no", "e

```

# ds_repeat_call_polygon_131a（2026-12-14 19:35 JST 作成）

## 仮説
polygon の 0x131a714d… は 0x25a4b842…（router）を selector 0xd9f0f7f5 / 0xd286f3cf / 0x9ebea88c で 24 時間に 120 回呼び、plausible（u_earner_follow: priced 13/16・プラス率 0.846・中央値 0.0955 ドル/回・ガス平均 0.0034 ドル）。同じ型が続くなら、まねた側の 1 回の純益は「受領 ERC20×llama 実価格 − 支払 ERC20×同実価格 − 実測ガス」で 0.05〜0.10 ドルになる。

## 測り方（判定役の指示 6 に合わせる）
- 直近 400 ブロック（約 13 分）の TARGET のログ → 一意な tx → 送信者が EARNER かつ宛先が TARGET のものだけ。既出 tx は state.seen で除外（二重計上しない）。
- 価格は coins.llama.fi の実価格、ガスは receipt の gasUsed×effectiveGasPrice×POL 実価格。推定は実値のみ。
- 除外（検証済み純益に入れない）: sender_not_earner / other_target / reverted / no_token_flow / unpriced / no_native_price / rpc_*。
- copy 型なので速さ勝負はしない。races は detect_block と winner_block・winner_tx_index を残すだけで won は常に 0（unknown を勝ちに数えない）。
- 我々の口座には入力トークンの残高が無いため eth_call の再現はできない（P20 と同じ）。よって純益は相手の実測フローを代理値にしたもので、他人の利益を勝ちに数えないよう won と切り離して est_net_usd / excluded を出す。

## 見込みと、前後で比べる指標
- 前: ds_repeat_call_polygon_afd2（同じ router を叩く別の稼ぎ手 0xafd2…）は opportunities 0 / priced_txs 0 / errors 7 / sender_not_earner 157（19:00 時点）。観測窓 700 ブロックに相手の取引が無かった。
- 後（この単位）: 17〜18 時台の 2 回で priced_flows >= 3、est_net_usd 中央値 > +0.05 ドル、positive 比率 >= 0.6。excluded.unpriced が priced_flows より少ないこと。
- 悪い印: opportunities 0 が 24 時間続く（活動時間を外している）、est_net_usd 中央値 < 0（まねても採算が合わない＝この手口は捨てる）、unpriced が priced の 2 倍以上（価格が取れない）。
- 待っている出来事: 次に 17〜18 時台をまたぐ 2 回の実行。

## 取れなかった記録
- 送信者 ≠ EARNER のログが多い場合、TARGET は複数の裁定 bot が共有する router で、稼ぎ手の活動は時間帯依存（16〜18 時 JST）。窓を 13 分より広げると RPC 消費が増えるため、窓ではなく実行時刻で合わせる。
- 未知トークン（llama に価格が無い）が多い場合は unpriced として除外し、est_net_usd には入れない。

