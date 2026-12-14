# ds_sonic_ws_usdc_xvenue（DeepSeek 作り手、2026-12-15 07:35 JST、new_unit）

## なぜ
判定役 07:20 の指示どおり、最優先の copyable な稼ぎ手 sonic-0x63b7028a（u_earner_follow: plausible・21 件・+4.83 USD・プラス 71.4%）をまねる。既存の ds_sonic_copy_swap_63b7 / ds_sonic_backrun_63b7 と同じ手口なので、同じ wS/USDC ペアの別プール（dexscreener で列挙する Sonic の全会場）へ広げ、こちらの 50 USD サイズ・プールの fee() の実測手数料・実測ガスで純益を測る（本人アドレスでの再生はしない=P35）。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md（u_earner_follow: plausible・21 件・純益 +4.83 USD・プラス 71.4%・平均ガス 0.0002 USD、判定役 07:20 の copyable）: sonic 0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695（swap selector 0xa026383e）/ 0xe4ba08712c404042b8eefc3fdf3b603c977500df（swap selector 0xc67fe489）、売買するトークン wS 0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38・USDC 0x29219dd400f2bf60e5a23d13be72b486d4038894

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": -0.285915, "positive": 0, "errors": 0, "latest": {"block": 84092113, "detect_block": 84092113, "winner_block": null, "race": "unknown", "gap_pct": 0.1288, "gap_pct_median_24h": 0.1288, "buy": {"dex": "equalizer", "pair": "0xb1bc4b830fcba2184b92e15b9133c41160518038", "ws_usd": 0.02329, "fee_pct": 0.3, "fee_raw": null, "liq_usd": 10963}, "sell": {"dex": "beets", "pair": "0x3849ad7f879f8b8f5f41807dc2a6940765d8f14e", "ws_usd": 0.02332, "fee_pct": 0.3, "fee_raw": n

```

# ds_sonic_ws_usdc_xvenue（2026-12-15）

## 仮説
- 判定役 2026-12-15 07:20 の指示どおり、copyable の sonic-0x63b7028a（u_earner_follow: plausible・21 件・+4.83 USD・プラス 71.4%・平均ガス 0.0002 USD）をまねる。
- この稼ぎ手は Sonic の wS (0x039e2fb6…) と USDC (0x29219dd4…) を、0x5543c617…（selector 0xa026383e）と 0xe4ba0871…（selector 0xc67fe489）の 2 会場で売買している（notes/earners/sonic-0x63b7028a.md。同じペアを逆方向に売買する sonic-0x0c56d614 も参照）。
- 同じペアの全会場（dexscreener で列挙、流動性 1 万ドル以上）の wS の USD 価格を比べ、安い会場で買って高い会場で売る想定の純益を、こちらの少額サイズ 50 USD で見積もる。本人アドレスでの再生はしない（P35）。

## 測定方法
- 価格: api.dexscreener.com/latest/dex/tokens/{wS,USDC} の sonic ペアの priceUsd / priceNative から wS の USD 価格。
- 手数料: 各プールに中継 research/sonic 経由で eth_call `fee()`（0xddca3f43）を打ち、100/500/2500/3000/10000 ならその料率、読めなければ 0.3%。
- ガス: eth_gasPrice × 250,000 gas × wS 価格（S と同値とみなす中央値）。
- 純益 = 50 USD × 価格差% − 往復手数料 − スリッページ 0.05%×2 − ガス。機会は価格差 0.10% 以上で数える。レースは unknown（同一ブロックの競合は見ていない）。

## 結論の見込み
- 会場間の wS/USDC の差は普段 0.05% 未満で、0.10% 以上は大口の売買の直後に出る。0.05% の v3 会場が絡めばプラスが残り、0.3% の v2 系だけならマイナス。positive が出るかで見分ける。

## 前後で比べる指標
- opportunities / est_net_usd / positive / gap_pct の中央値 / errors。
- 既存の ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7（同じ 63b7 の手口）と並べ、こちらの見積もりが本人アドレス再生（P35）になっていないことを確かめる。

