# ds_scout_bridged_lag_l2（DeepSeek 作り手、2026-12-14 21:58 JST、new_scout）

## なぜ
判定役の指示でまねる価値のある稼ぎ手（copyable）が0人のため新規botは作らず、試験中の bridged-asset-lag 型（notes/sources/nomipoyo.md）を調べる scout を作る。research レーンの中継で base/optimism/arbitrum/linea/scroll の Transfer(from=0x0) ログ（ブリッジ mint）を読み、そのトークンのプールの Swap(v2/v3) ログと取引の receipt から送信者・呼び出し先のトークン純増を dexscreener の実価格で評価し、実測ガスを引いて稼いでいるアドレスを拾う。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why にどのイベントを調べるかを記載。型の出典は notes/sources/nomipoyo.md（bridged-asset-lag、試験中 2026-12-15 20:00 まで）。計測手順（Swap ログ→receipt→トークン純増×実価格−実測ガス）は ds_scout_thin_backrun_newchains と同じ。

## 試運転の結果
```
{"opportunities": 6, "est_net_usd": 57.3494, "positive": 2, "errors": 0, "errors_detail": [], "earners": [{"chain": "arbitrum", "address": "0xc0ce0031509daa63fa9b325f311daa5ce89f1f6d", "contract": "0x68b3465833fb72a70ecdf485e0e4c7bd8665fc45", "method": "bridged asset thin-pool swap: 0x0 \u304b\u3089 mint \u3055\u308c\u305f USDC \u30921\u3064\u306e\u30d7\u30fc\u30eb\u3067\u58f2\u8cb7\uff08\u89b3\u6e2c\u6642\u306e\u672c\u62e0\u5730\u6bd4 +152053.0%\uff09\u3002\u7d14\u76ca\uff1d\u9001\u4fe1\u8005\u

```

# ds_scout_bridged_lag_l2（bridged-asset-lag 型の scout、2026-12-14 22:00 JST・この回 6/6）

## 仮説
ブリッジで 1:1 に mint される資産（0x0 からの Transfer を受けるトークン）は、新しいチェーンの薄いプールで本拠地の価格から遅れる・ずれる（notes/sources/nomipoyo.md の型）。
そのずれを取っている送信者は、同じプールで繰り返しプラスの純増（受取×実価格−支払×実価格−実測ガス）を出しているはず。

## 測り方
- research レーンの中継で base / optimism / arbitrum / linea / scroll の直近 300 ブロックの Transfer(from=0x0) を読み、mint されたトークン（ブリッジ資産の候補）を上位2件/チェーン拾う。
- そのトークンの dexscreener のペア（同じチェーン・トークンが base 側・流動性 1,000 ドル以上・volume 最大）を1本選び、同シンボルで最大流動性のペア（本拠地）の priceUsd と比べてずれ % を出す。
- そのペアの Swap（v2/v3）ログを同じ窓で読み、各取引の receipt から tx.from と tx.to のトークン純増を集計し、dexscreener の実価格で評価、実測ガス（gasUsed×effectiveGasPrice×ETH 実価格）を引く。
- 純増が大きい方を稼いでいる主体として earners に記録する（上位10件まで。address / contract / method / count_24h / est_profit_usd_24h / gas_usd_avg / speed_race / evidence_tx）。

## 見込み
観測窓 300 ブロックは短いので初回は priced_swaps が少ない見込み。既存の ds_scout_thin_backrun_newchains は 6 チェーン・40 swap を 6.6 秒で処理しているので、この scout（5 チェーン・トークン2件/チェーン・swap3件/ペア）も 60 秒に収まる見込み。

## 前後で比べる指標
- earners_count（0→1 以上）、priced_swaps（0→5 以上）、chains_ok（0→5）、chains_err、errors、sec
- notes/earners に ds_scout_bridged_lag_l2 由来のファイルが増えたか（型の出典つきの稼ぎ手が何件増えたか）

## 落とし穴（判定役への注記）
- 本拠地価格をシンボル一致の検索で引くため、同名の別トークンを拾う可能性がある。|dev| が 50% を超える行は receipt で確かめてから採る。
- ブリッジ mint は spam トークンでも出る。DEX ペア・流動性・volume で落としているが、上位2件/チェーンに入ると本来のブリッジ資産が漏れる可能性がある（次の回で WINDOW を広げるか、mint 元のコントラクトで絞る）。
- 純増の評価は tx.from と tx.to の大きい方を採る。どちらも利益を保持しないパススルー型の router は正しく拾えない。

