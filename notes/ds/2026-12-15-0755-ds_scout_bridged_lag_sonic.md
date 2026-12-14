# ds_scout_bridged_lag_sonic（DeepSeek 作り手、2026-12-15 07:55 JST、new_scout）

## なぜ
Sonic のブリッジ資産 USDC.e とラップ資産 wS の薄いプールのずれ（bridged-asset-lag 型）を、copyable の稼ぎ手 sonic-0x63b7028a と同じトークンペアで探す scout を作る。research レーンで wS/USDC.e の Transfer ログを読み、同一 tx 内の正味増減を DefiLlama 実価格で評価して、繰り返しプラスの住所を notes/earners に送る。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md（u_earner_follow: copyable、22 tx・+6.06 USD・プラス 72.7%、selector 0xa026383e → 0x5543c6176feb9b4b179078205d7c29eea2e2d695、トークン wS 0x039e2fb6… / USDC.e 0x29219dd4…）。scout のため根拠の代わりに why に観測イベント（Transfer topic0 0xddf252ad… on sonic USDC.e / wS）を記載。型は bridged-asset-lag（notes/sources/nomipoyo.md）。

## 試運転の結果
```
{"opportunities": 108, "est_net_usd": 22561.7094, "positive": 10, "errors": 1, "earners": [{"chain": "sonic", "address": "0x324963c267c354c7660ce8ca3f5f167e05649970", "contract": "0x5543c6176feb9b4b179078205d7c29eea2e2d695", "method": "bridged-asset-lag \u578b\u306e\u89b3\u6e2c: \u540c\u4e00 tx \u5185\u306e wS/USDC.e \u6b63\u5473\u5897\u6e1b\uff08Transfer \u00d7 DefiLlama \u5b9f\u4fa1\u683c\uff09\u2212\u30ac\u30b9\u6982\u7b97 0.0003 USD\u3002\u53d7\u76ca\u8005\u3002\u7a93 900 \u30d6\u30ed\u30c3\

```

# ds_scout_bridged_lag_sonic（2026-12-15）

## 仮説
Sonic の USDC.e（0x29219dd400f2bf60e5a23d13be72b486d4038894）はブリッジ資産、wS（0x039e2fb66102314ce7b64ce5ce3e5183bc94ad38）はネイティブのラップ。このペアの薄いプールでは本拠地価格からずれやすく、同一取引の中で wS を支払って USDC.e を受け取る（またはその逆）住所の正味評価がプラスになる取引が繰り返し出る。copyable の稼ぎ手 sonic-0x63b7028a が同じ wS/USDC.e を selector 0xa026383e → 0x5543c6176feb9b4b179078205d7c29eea2e2d695 で扱っている。

## 測定方法
- research/sonic の直近 900 ブロックを 300 ずつ分割し、USDC.e と wS の Transfer ログ（topic0 0xddf252ad…）を取得（X-QD-Caller で自己申告）。
- tx ごとに住所別の正味（受取 − 支払）を集計し、USDC.e と wS の両方を動かした住所だけを対象に、DefiLlama coins API（coins.llama.fi）の実価格で USD 換算、ガス概算 0.0003 USD（sonic-0x63b7028a の実測 0.000225 に近い値）を引く。
- 正味 0.05 USD 以上の住所を上位 10 件 earners として返す。最初の証拠 tx の from が住所と一致するかを eth_getTransactionByHash で確かめ、method に「実行者 / 受益者」を書く。
- count_24h は観測窓（900 ブロック≒15 分）の回数で、24 時間換算ではない。

## 前後で比べる指標
- 作成前：Sonic の copyable は sonic-0x63b7028a の 1 人のみ（u_earner_follow: 22 tx・+6.06 USD・プラス 72.7%）。Sonic の他の稼ぎ手 0x0c56d614 は edge unproven。
- 作成後：ds_scout_bridged_lag_sonic の earners 件数・positive・est_net_usd、u_earner_verify が新候補を plausible とした件数、u_earner_follow の copyable（1→2 以上か）。

## 注意・限界
- 同一 tx 内の正味しか見ないため、買い→ブリッジ→売りが複数 tx にまたがる取引は拾えない。それは別の窓・別の scout の役割。
- ルーターの正味はほぼ 0 で MIN_USD のしきい値により落ちるが、完全ではない。数字は判定役の verify 前のもの。
- p_ws が DefiLlama から取れない回は評価せず errors=1 で返す（wS 支払を無視した過大評価を防ぐ）。
- 清算の新規は作らない方針（judge）に従い、これは bridged-asset-lag 型の scout。署名・送金・割り込みはしない。
