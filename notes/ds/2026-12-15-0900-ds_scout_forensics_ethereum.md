# ds_scout_forensics_ethereum（DeepSeek 作り手、2026-12-15 09:00 JST、new_scout）

## なぜ
notes/earners の 12 件は avalanche/bsc/sonic/optimism/mantle/arbitrum/gnosis で、ethereum の稼ぎ手が 1 件も無い。forensics scout は 9 チェーンにあるのに ethereum だけ抜けているので、Ethereum 本体の直近ブロックを流し見して（receipt の ERC20 Transfer × DefiLlama 実価格 − 送付ネイティブ − ガス）、同じアドレスが繰り返しプラスを出している相手を見つける。

## まねる相手（根拠）
scout のため根拠の相手は不要（why に調査対象を記載）。既存の ds_scout_forensics_*（arbitrum/avalanche/base/bsc/linea/optimism/polygon/sonic/unichain）と同じ手口・同じ集計（Transfer ログ × coins.llama.fi 実価格 − ネイティブ − ガス、24 時間に伸長）。notes/earners に ethereum の記録は 0 件。new_unit にしなかった理由：u_earner_follow で「取引10件以上・プラス7割以上」を満たすのは sonic-0x63b7028a（25 件・0.76）だけで、その手口は ds_sonic_* が既に 6 本あるため。

## 試運転の結果
```
{"errors": 0, "opportunities": 1, "est_net_usd": 955875.8235, "positive": 1, "earners": [{"chain": "ethereum", "address": "0x8132a69ec29d4aab3a409a3dc7ea42ece9d4fdcb", "contract": "0x5e98ded9dd0e21fd8c5bca040ccd535ad88dff01", "method": "swap/arb \u7cfb tx \u306e\u547c\u3073\u51fa\u3057\u5148\u30c8\u30fc\u30af\u30f3\u6b63\u5473\u5897\u6e1b\uff08receipt \u306e Transfer \u00d7 DefiLlama \u5b9f\u4fa1\u683c\uff09\u2212\u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6\u2212\u30ac\u30b9\u3002selector 0x5705ae

```

# ds_scout_forensics_ethereum（2026-12-15 09:00 JST 追加）

## 仮説
- notes/earners の 12 件は avalanche/bsc/sonic/optimism/mantle/arbitrum/gnosis のみで、**ethereum の記録が 0 件**。
- forensics scout は arbitrum/avalanche/base/bsc/linea/optimism/polygon/sonic/unichain の 9 チェーンに在るが、**ethereum だけ抜けている**（Ethereum 本体は paper の対象にしてよい）。
- Ethereum 本体でも「同じアドレスが繰り返しプラスを出す」相手（裁定・スワップの繰り返し）は見つかるはず。

## 測定方法（既存 ds_scout_forensics_* と同じ手口）
- research レーン（http://127.0.0.1:8545/research/ethereum、X-QD-Caller: ds_scout_forensics_ethereum）で直近 5 ブロックの tx を取り、selector 付きの tx を均等に 20 件標本抽出（transfer/approve は除外）。
- receipt の ERC20 Transfer（topic0 0xddf252ad…、topics 3 つ）から tx.from のトークン正味増減を集め、DefiLlama（coins.llama.fi）の実価格と decimals で USD 換算。
- 純益 = トークン正味増減の USD − 送付ネイティブ（WETH 価格を代理）× value − ガス（gasUsed × effectiveGasPrice × WETH 価格）。
- (tx.from, tx.to) ごとに合計・プラス回数・ガス平均・証拠 tx・selector を集計し、窓（5 ブロック ≒ 60 秒）を 24 時間に伸長して earners（上位 10 件）に返す。
- 読み取りのみ。送信・署名・ファイル操作なし。step は 45 秒で打ち切り（60 秒以内）、INTERVAL_SEC 900。

## new_unit を作らなかった理由
- u_earner_follow で「取引 10 件以上・プラス 7 割以上」を満たすのは sonic-0x63b7028a（25 件・0.76・copyable）だけで、その手口の ds_sonic_* は既に 6 本ある（判定役の指示：sonic-0x63b7028a は十分）。
- unichain-0x2ab62fc2（正 47%）・sonic-0x0c56d614（正 49%）は 7 割に届かず、owncall/copy_swap 系の単位も既にあるため、まねるより先に「ethereum の稼ぎ手の母数」を増やすほうが差が大きい。

## 結論の見込み
- Ethereum はガス代が高いので、1 回の利益がガスを上回る相手（スワップ/裁定の反復）だけがプラスに残る。
- 窓が 5 ブロック・標本 20 件と小さいので、1 回で出る確率は低い（数回〜十数回で 1 件出れば成功）。出た候補は u_earner_verify が receipt で確かめる。

## 前後で比べる指標
- notes/earners の ethereum 件数（**前 0 → 後 1 以上**）
- earners_found・sampled_txs・priced_txs・tokens_priced・errors の推移
- 中継 research の消費（relay_stats の denied が増えていないか）

