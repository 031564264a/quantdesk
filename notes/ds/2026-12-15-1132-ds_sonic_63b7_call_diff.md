# ds_sonic_63b7_call_diff（DeepSeek 作り手、2026-12-15 11:32 JST、new_unit）

## なぜ
notes/earners/sonic-0x63b7028a.md の copyable な稼ぎ手（0x63b7028a…）が 0x5543c6… の selector 0xa026383e で行う wS/USDC.e swap を対象に、同じ calldata を相手アドレスと当方 paper アドレスの両方で eth_call して当方の差分が出るかを測る。既存の cx_sonic_* や owncall 計測と重複しないよう、eth_call の成否と戻り値の一致、detect_block/winner_block の競争結果、実測トークン純増減×DefiLlama価格−実測ガスによる 0.50 USD 上限の推定純益を返す。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md（address 0x63b7028a28b04f5aedd1406718880177e695b220、called contract 0x5543c6176feb9b4b179078205d7c29eea2e2d695、function selector 0xa026383e の wS/USDC.e swap）; u_earner_follow で verdict=plausible / edge=copyable（priced 25 txs、+15.39 USD、positive 76%、gas avg 0.0002 USD）。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": 0.0, "positive": 0, "errors": 0, "swaps_checked": 1, "own_call_ok": 0, "earner_call_ok": 1, "same_return": 0, "size_cap_usd": 0.5, "block": 84099657, "scan": [84099158, 84099657], "prices": {"0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38": 0.02341, "0x29219dd400f2bf60e5a23d13be72b486d4038894": 0.9999}, "latest": [{"tx": "0xad075dfa4317b80b6130c760579648afd314ebe073506863ad26467e6a277d22", "block": 84099595, "detect_block": 84099657, "winner_block": 84099595, "rac

```

# ds_sonic_63b7_call_diff（仮説・測定・結論の見込み）

## 根拠
- notes/earners/sonic-0x63b7028a.md: 0x63b7028a28b04f5aedd1406718880177e695b220 が 0x5543c6176feb9b4b179078205d7c29eea2e2d695 の selector 0xa026383e を呼ぶ wS/USDC.e swap を 25 件（価格付き）、+15.39 USD、76% プラス。
- u_earner_follow で verdict=plausible / edge=copyable。判定役 2026-12-15 11:20: copyable は sonic-0x63b7028a のみ。同じ取引の eth_call で当方の差分が出るかを測る単位を優先。

## 仮説
- 相手の tx と同じ calldata を当方 paper アドレス 0x000000000000000000000000000000000000dead から eth_call すると、コントラクトが送信者の残高・許可を引くため revert するかもしれない。
- eth_call の成否・戻り値の一致と、receipt の実トークン純増減×DefiLlama 実価格−実測ガスから、当方の 0.50 USD 上限での純益を測る。
- 競争は detect_block（観測ブロック）と winner_block（相手 tx のブロック）で lost/unknown を記録する。

## 測定方法
- Sonic の paper レーンで、直近 500 ブロックの WS/USDC Transfer ログから earner が送信者の tx を拾う（state.seen で重複除外）。
- tx の receipt から WS/USDC の正味増減を算出し、DefiLlama 実価格（coins.llama.fi）で評価。ガスは gasUsed×effectiveGasPrice×wS 価格。
- 同じ input を from=earner と from=paper で block-1 に eth_call し、成否と戻り値を比較する。
- 推定純益は 0.50 USD のサイズ上限に比例縮小し、ガスを引く。

## 結論の見込み
- own_call_ok > 0 なら copy 実行の道がある。own_call_ok == 0 ならコントラクトが送信者依存で、approve 等の準備が必要と分かる。
- 数字で判断：1 日あたり swaps_checked、own_call_ok、same_return、opportunities、est_net_usd、positive、errors。

## 前後で比べる指標
- 変更前（新規）: 未測定。
- 変更後: opportunities / est_net_usd / positive / own_call_ok / same_return / errors を runner 成績表と notes で比較。
- 良い印: own_call_ok > 0、same_return / own_call_ok > 0.5、positive > 0。悪い印: own_call_ok が 24 時間 0 のまま、errors が増え続ける。

