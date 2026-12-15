# ds_sonic_0c56_copy_swap（DeepSeek 作り手、2026-12-15 10:58 JST、fix_unit）

## なぜ
判定役の指示2に従い、ds_sonic_0c56_copy_swap を修正する。本人 receipt の資産差分を当方の成績から切り離し、当方アドレス 0x721c… からの eth_call 成否・拒否理由・使用ガス・同ブロックのガス価格を別々に記録する。

## まねる相手（根拠）
notes/earners/sonic-0x0c56d614.md・0x0c56d61464c626d57f5360c865c7bd1edcd09aa3 → 0xe4ba08712c404042b8eefc3fdf3b603c977500df・swap(selector 0xc67fe489 / 0xf59a7099)

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 0.0, "positive": 0, "errors": 1, "observed_txs": 2, "sim_ok": 0, "sim_revert": 2, "priced_txs": 2, "earner_net_usd_separate": -0.18928, "our_delta_usd": null, "samples": [{"tx": "0xb9c6b477457a382e5b3de1337d28ce70b88d93ffac343511c84f259c774ca82a", "block": 84098706, "selector": "0xf59a7099", "sim_ok": false, "revert_reason": "{'code': 3, 'message': 'execution reverted: STF', 'data': '0x08c379a00000000000000000000000000000000000000000000000000000000000000020000

```

# ds_sonic_0c56_copy_swap 修正（2026-12-15 判定役指示2）

## 仮説
- 旧版は本人 receipt の資産差分を当方の推定純益に混ぜていた（P35 と同型）。
- 直すには、本人の差分（earner_net_usd_separate）と、当方アドレス 0x721c… からの eth_call 成否（sim_ok）を分ければよい。
- 当方の全資産差分は eth_call だけでは取れないので未計測（our_delta_usd=None）とし、利益は数えない。

## 測定方法
- 初回は 600 ブロック窓、以降は前回カーソルから Sonic の 0x0c56… の Transfer ログで tx を拾い、to=0xe4ba…・selector 0xc67fe489 / 0xf59a7099 に絞る。
- 本人 receipt の Token Transfer 正味 − ガス（effectiveGasPrice）で earner_net_usd_separate を計算（当方成績には入れない）。
- 同じ calldata を from=0x721c2C3c94f6A5ad72673aefd150A405Ce79a1D3・block-1 で eth_call し、sim_ok / sim_revert・拒否理由を記録。
- 使用ガス、effectiveGasPrice、同ブロック baseFee を samples に別々に残す。

## 見込み
- sim_ok は当方アドレスに Sonic の残高・allowance が無いため 0 の見込み。拒否理由が残高不足/allowance に分類できれば次の修正（state override か資金準備）に進める。
- 本人の利益は引き続き別集計で、当方の positive は 0 のまま。

## 前後で比べる指標
- 同一窓の対象 tx 数、sim_ok、sim_revert、priced_txs、errors。
- 旧版の「本人差分を当方 est_net_usd に入れた件数」→ 0 件（est_net_usd は常に 0）。

