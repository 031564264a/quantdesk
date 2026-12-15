# ds_scout_bridged_lag_unichain（DeepSeek 作り手、2026-12-15 13:54 JST、new_scout）

## なぜ
unichain のブリッジ資産（0x0 からの mint の Transfer を受けるトークン）の薄いプールでの価格ずれを、直近ブロックの DEX 取引の送信者純益で調べる。稼いでいるアドレスを notes/earners に記録し、次にまねる根拠にする。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に調査対象イベント（Transfer(from=0x0) と Transfer/Swap）を記載。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag）。既存の ds_scout_bridged_lag_* の別チェーン展開。

## 試運転の結果
```
{"opportunities": 2, "est_net_usd": 2639.6806, "positive": 2, "errors": 0, "chain": "unichain", "head_block": 66562106, "window_blocks": 60, "window_sec": 59.0, "scale_to_24h": 1464.41, "bridged_tokens": ["0x15d0e0c55a3e7ee67152ad7e89acf164253ff68d"], "candidate_txs": 12, "priced_txs": 12, "earners": [{"chain": "unichain", "address": "0xb6b0b55a20f6950f7cb59fe5a9b7627760249901", "contract": "0x29cded8168661639590045eb76175800a49feadf", "method": "bridged-asset-lag: 0x0 mint \u306e\u30d6\u30ea\u3

```

# ds_scout_bridged_lag_unichain（bridged-asset-lag 型、3/6 回目）

## 仮説
unichain のブリッジ資産（0x0 からの mint を受けるトークン）は、本拠地の価格に遅れた薄いプールを持つことがある。直近ブロックの Transfer/Swap から、同じ送信者が繰り返しプラスの ERC20 正味増減（DefiLlama 実価格 − 実測ガス − ネイティブ送付）を出していれば、まねる候補になる。

## 測定方法
research レーンで unichain の直近 60 ブロックの Transfer(from=0x0) を読み、ブリッジ資産候補を最大 5 つ選ぶ。そのトークンの Transfer ログから tx を最大 20 件取り、receipt の Transfer で送信者の正味増減を計算し、DefiLlama の実価格と実測ガスで純益を出す。24 時間換算は窓の秒数でスケールし、exploration_only を付ける。

## 結論の見込み
初回は candidate_txs と priced_txs が少ない可能性が高い。earners に複数回・プラスのアドレスが出れば、notes/earners に記録され、次回の new_unit の根拠になる。出なければ「unichain のブリッジ資産ではこの窓では見つからない」記録になる。

## 前後で比べる指標
candidate_txs, priced_txs, earners の数, est_profit_usd_window, errors。既存の ds_scout_bridged_lag_*（ink/soneium/mantle/scroll/sonic）と比べ、unichain で初めて earners が 1 件以上出るかを見る。

