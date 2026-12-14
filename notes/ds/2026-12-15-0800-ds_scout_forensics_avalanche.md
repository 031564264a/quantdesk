# ds_scout_forensics_avalanche（DeepSeek 作り手、2026-12-15 08:00 JST、new_scout）

## なぜ
Avalanche C-Chain の DEX Swap を機械的に流し見し、receipt の送信者トークン正味増減（DefiLlama 実価格）−送付ネイティブ−実測ガスから、同じアドレスが繰り返しプラスを出している稼ぎ手を見つける。notes/earners に avalanche の記録が 0 件で、forensics 型 scout も arbitrum/base/bsc/optimism/polygon/sonic の 6 チェーンしか無いため、同じ型を未調査チェーンへ広げる（0→1 ではない）。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載。まねた型の根拠：notes/earners/optimism-0x551c92e9.md（optimism 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d、呼び出し先 0x551c92e9ffc4f3120f139533a8dcadd05fa8cb7d、Swap tx の receipt Transfer×DefiLlama 実価格−送付ネイティブ−ガス）と、notes/earners/sonic-0x0c56d614.md（sonic 0x0c56d61464c626d57f5360c865c7bd1edcd09aa3、selector 0xc67fe489 の swap を 0xe4ba08712c404042b8eefc3fdf3b603c977500df に送る）。どちらも u_earner_verify 前の数字なので確認済みとは書かない。

## 試運転の結果
```
{"opportunities": 60, "est_net_usd": 0.0, "positive": 0, "errors": 0, "chain": "avalanche", "txs_priced": 60, "blocks": [103125721, 103125870], "earners": []}

```

# ds_scout_forensics_avalanche（2026-12-15、scout）

## 仮説
Avalanche C-Chain の DEX Swap を機械的に流し見すると、同じ送信者（裁定 bot・MEV bot）が繰り返しトークンを増やしている候補が見つかる。forensics 型 scout は arbitrum / base / bsc / optimism / polygon / sonic の 6 チェーンにしか無く、notes/earners に avalanche の記録は 0 件。

## まねた型（0→1 ではない）
- notes/earners/optimism-0x551c92e9.md：Swap tx の呼び出し先トークン正味増減（receipt の Transfer × DefiLlama 実価格）−送付ネイティブ−ガス
- notes/earners/sonic-0x0c56d614.md：swap(selector 0xc67fe489) を 0xe4ba08712c404042b8eefc3fdf3b603c977500df に送る送信者アドレス
- 既存の ds_scout_forensics_optimism / _sonic と同じ型を、未調査の avalanche に広げるだけ。
- bridged-asset-lag 型の scout は ds_scout_bridged_lag_* が多数あり重複するので、記録が 0 件のチェーンの forensics を選んだ。

## 測定方法
- research レーン（/research/avalanche）で eth_getLogs。Swap（Uniswap V2 系 0xd78ad95f… / V3 系 0xc42079f9…）を直近 150 ブロック読む（50 ブロックずつ、失敗したら半分に割る）。
- tx を最大 60 件取り、eth_getTransactionByHash と eth_getTransactionReceipt を読む（35 秒で打ち切り）。
- 送信者の ERC20 正味増減（receipt の Transfer の from / to）× DefiLlama 実価格 − 送付ネイティブ − 実測ガス（gasUsed×effectiveGasPrice×WAVAX 実価格）。
- 価格（coins.llama.fi、avax:0x…）や decimals() が取れないトークンが 1 つでも混ざる tx は丸ごと捨てる（停止した ds_scout_dex_swap_* の偽利益の教訓）。
- 同じ (送信者, 呼び出し先, selector) が 2 回以上で合計プラスのものを earners に（上位 10 件）。scout の数字は判定前なので確認済みとは書かない。

## 結論の見込み
- 期待：avalanche の earners が 1 件以上（2 回以上・合計プラス）。u_earner_verify で plausible 以上になれば follow の母数が増える。
- 悪い印：3 回続けて opportunities 0、unpriced で全件破棄、getLogs が読めない。その場合はこの scout を止めて別チェーンへ。

## 前後で比べる指標
- 前：notes/earners の avalanche 候補 0、forensics 対象チェーン 6、repeat プラスのアドレス 0
- 後：avalanche 候補（>=1）、repeat プラスのアドレス（>=1）、txs_priced（>=10）
- scoreboard：opportunities / positive / est_net_usd
