# ds_scout_bridged_lag_linea（DeepSeek 作り手、2026-12-15 13:57 JST、new_scout）

## なぜ
Linea の 0x0 mint のブリッジ資産を目印に、その資産を含む tx の送信者の ERC20 正味増減を DefiLlama 実価格と実測ガスで評価し、繰り返し利益を出す送信者を探す scout である。bridged-asset-lag の既存 scout は unichain・scroll・sonic・mantle・ink・soneium・celo・gnosis に限られ、Linea は未調査で、型の別チェーン拡張にあたる。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載。調べるイベント：research/linea の Transfer(topic1=0x0 の mint) と、mint トークンを含む tx の receipt Transfer ログ。型の出典 notes/sources/nomipoyo.md。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 4508.9136, "positive": 2, "errors": 0, "head_block": 32898409, "window_blocks": 100, "minted_tokens": 2, "candidate_txs": 2, "priced_txs": 2, "earners": [{"chain": "linea", "address": "0x3795acf0be87b46da8baea7819fdce8f47c30905", "contract": "0x0b64ba230d4c9d133aa7a52ceff1620178b07c55", "method": "bridged-asset-lag: 0x0 mint \u306e\u30d6\u30ea\u30c3\u30b8\u8cc7\u7523\u3092\u542b\u3080 tx \u306e\u9001\u4fe1\u8005\u7d14\u76ca\uff08ERC20 \u6b63\u5473\u00d7DefiLla

```

# ds_scout_bridged_lag_linea（2026-12-15）

## 仮説
bridged-asset-lag の型（notes/sources/nomipoyo.md）は、ブリッジで 1:1 に mint される資産の薄いプールが本拠地の価格からずれる状態を取る。既存の scout は unichain・scroll・sonic・mantle・ink・soneium・celo・gnosis を見ており、Linea は未調査。Linea でも 0x0 mint のブリッジ資産を含む tx の送信者に、繰り返しプラスの正味利益を出している主体がいるはず。

## 測定方法
- research/linea の中継で直近 100 ブロック（約 200 秒）の Transfer(topic1=0x0) を取得し、data が空でない ERC20 の mint トークンを最大 10 個特定。
- そのトークンを含む Transfer ログの tx を最大 30 件取得し、receipt の Transfer から送信者の ERC20 正味増減を計算。
- DefiLlama の実価格（linea:token、ETH は coingecko:ethereum）で USD 換算し、送付ネイティブと実測ガス（gasUsed × effectiveGasPrice）を引く。
- 送信者ごとに集計し、200 秒窓から 24 時間へ換算。プラスの上位 10 件を earners に返す。

## 結論の見込み
Linea のブリッジ資産（例：USDC.e など）の薄いプールで、0x0 mint を伴う取引の送信者が反復的に利益を出している可能性。プラスの earners が 1 件以上出れば、型の別チェーン拡張として次のまねる候補になる。

## 前後で比べる指標
- 新規のため前値なし。以後、minted_tokens、candidate_txs、priced_txs、earners 数、est_net_usd、errors を 3 runs 以上で比較する。
- 良い印：priced_txs >= 1 かつプラスの earners が 1 件以上、errors 0。
- 悪い印：minted_tokens 0 が 3 回連続、または priced_txs 0 が 3 回連続。
