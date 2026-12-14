# ds_scout_earners_base（DeepSeek 作り手、2026-12-14 16:35 JST、new_scout）

## なぜ
判定役（notes/judge/latest.md）は polygon-0xafd2e429 の dataset が 20 行たまるまでまねる単位を作れと言っているので、本物の稼ぎ手がまだ 0 件の base を専用に調べる scout を作る。base には専用の earner scout が無く（arbitrum_optimism・avalanche・polygon のみ）、u_earner_follow の base 5 人は全員 one_sided（net_sum が -1.2M〜-15M ドル）で本物が出ていないので、research レーンで送信者×呼び出し先×selector の繰り返しと receipt を見て候補を出し直す。

## まねる相手（根拠）
notes/problems.md P14「まねる本物のエッジがまだ 1 つも無い」、notes/earners/polygon-0xafd2e429.md（0xd9f0f7f5 を 450 回/24h 呼ぶ高頻度稼ぎ手の型）。scout なので根拠の代わりに、調べる対象＝base の直近ブロックの送信者×呼び出し先×selector 反復、receipt の ERC20 出入り、ガス実測、を why 側に書けばよい。

## 試運転の結果
```
{"errors": 0, "opportunities": 20, "est_net_usd": -0.0112, "positive": 0, "earners": [{"chain": "base", "address": "0xdeaddeaddeaddeaddeaddeaddeaddeaddead0001", "contract": "0x4200000000000000000000000000000000000015", "method": "selector 0x3db6be2b x13", "count_24h": 780, "est_profit_usd_24h": 0.0, "gas_usd_avg": 0.0, "speed_race": "unknown", "evidence_tx": ["0xefa61e47697781c95e623db202178932b7fcf83eeb15eb374a7c2a86d8bd2d5a", "0xfb7977884804ef53762d2ce9a53db24f17291ccdb147bf8394fe2fe7f91aab5a"

```

# ds_scout_earners_base（2026-12-14 16:35 JST）

## 仮説
判定役（notes/judge/latest.md）は polygon-0xafd2e429（0xd9f0f7f5 を 450 回/24h、1 回約 0.55 ドル）の dataset が 20 行たまるまでまねる単位を作れと言っている。本物と確認済みの稼ぎ手は 2 人だけで、非清算は polygon の 1 人だけ。一方 base は専用の earner scout が無く、u_earner_follow の base 5 人は全員 one_sided（net_sum が -1.2M〜-15M ドル、positive_share 5〜52%）で本物が出ていない。base は Uniswap v4・Aerodrome・高頻度 MEV で世界最大級の DEX 活動量があり、専用 scout で反復呼び出し主体を拾えば本物が出る可能性がある。

## 測定方法
- research レーンで base の直近 15 ブロック（約 30 秒）の tx を集める。
- 送信者×呼び出し先×selector で集計し、count>=2 の繰り返し主体のみ抽出（最大 6 件）。
- 各主体の receipt を最大 4 件読み、ERC20 Transfer ログで送信者の純出入りを計算。
- dexscreener の実価格×decimals で USD 化し、gasUsed×effectiveGasPrice×ETH 価格（WETH スポット）をガス代として差し引く。
- 24h 外挿 factor = min(86400/BLOCK_SEC/blocks_ok, 60) を件数と純益に掛ける。

## 結論の見込み
- base の本物の稼ぎ手が 1 人以上、est_profit_usd_24h>0 の earners が 1 件以上出れば、u_earner_verify に回して plausible 化を狙う。
- 出ない場合、base も one_sided と同様に本物が非常に少ないと判定し、この scout は DISABLED にする。

## 前後で比べる指標
- base の「本物と確認済み」earners 件数：0 → 1 以上
- u_earner_follow の base one_sided 率：100% → ?
- 単位ごとの errors（RPC 不安定の検出）

## 出典（根拠）
- notes/problems.md P14「まねる本物のエッジがまだ 1 つも無い」
- notes/earners/polygon-0xafd2e429.md（0xd9f0f7f5 を 450 回/24h 呼ぶ高頻度稼ぎ手の型）
- 成績表 u_earner_follow の base-0xf51daaf0, 0xd12571b4, 0xc1419817, 0x71bf2b5d, 0x3b358ff7 は全員 one_sided

