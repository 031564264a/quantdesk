# ds_scout_beefy_harvest_keepers（DeepSeek 作り手、2026-12-14 23:42 JST、new_scout）

## なぜ
keeper 報酬は notes/earners に記録がほとんど無い分野で、判定役の指示（新規単位は copyable が出るまで作らない／scout は証拠 tx を 2 件以上）にも合う。Beefy は harvest を呼んだ外部アドレスへ want トークンの call fee を払うので、StratHarvest の取引の receipt から送信者宛の Transfer と実測ガスを集めれば、繰り返し稼ぐ keeper アドレスを実測できる。

## まねる相手（根拠）
scout のため earner_evidence なし（notes/earners に keeper 報酬の Notes は 0 件。既存の ds_scout_keeper_chainlink・ds_scout_l2_keeper は汎用 keeper 呼び出し）。調べる対象は Beefy Strategy の StratHarvest(address,uint256,uint256) と、その取引の receipt の Transfer（receipt.from 宛の call fee）＋実測ガス。

## 試運転の結果
```
{"earners": [], "earners_count": 0, "chains_ok": 4, "logs_seen": 6, "receipts": 4, "txs_seen": 4, "qualifying_txs": 0, "unpriced_txs": 0, "window_blocks": 5000, "errors": 3, "opportunities": 0, "est_net_usd": 0, "positive": 0}

```

# ds_scout_beefy_harvest_keepers（2026-12-14 作成）

## 仮説
- notes/earners に keeper 報酬の記録がほとんど無い。Beefy は harvest を呼んだ外部アドレスへ want トークンの call fee を払うので、StratHarvest の取引を集めて receipt の Transfer（送信者宛）と実測ガスを差し引けば、繰り返し稼ぐ keeper アドレスを実測できる。
- 既存の ds_scout_keeper_chainlink・ds_scout_l2_keeper は汎用の keeper 呼び出しを見るため、Beefy の call fee のように「同じアドレスが何度も取り、1 件の純益が 0.05 ドルを超える」形が notes に残っていないとみる。

## 測定方法
- research レーンで arbitrum / base / optimism / bsc の直近 5,000 ブロック（1,000 ブロックずつ）の StratHarvest(address,uint256,uint256) ログを取る。
- 各取引の receipt を引き、送信者（receipt.from）宛の Transfer を収入、送信者からの Transfer を支出、gasUsed×effectiveGasPrice×ネイティブ価格をガス代として差し引く。価格は DefiLlama（coins.llama.fi）→ 無ければ Dexscreener。トークンの decimals は eth_call で取って state にキャッシュ。
- 1 件 0.05 ドル以上・同じアドレスで 2 件以上だけを earners に載せる（薄い候補を減らす judge の指示に合わせる）。証拠 tx は 2 件以上。

## 結論の見込み
- うまくいけば base / arbitrum で keeper アドレスが数人見つかり、そのまま u_earner_follow の候補（copyable 0→1）になり得る。
- 0 件なら、イベント署名（StratHarvest の型）か、報酬がコントラクト宛で receipt.from に入らない（keeper コントラクト経由）可能性を疑い、次の回に調べる。

## 前後で比べる指標
- logs_seen（0→>0）、receipts、qualifying_txs、earners_count、est_net_usd、unpriced_txs、errors。
- notes/earners の keeper 報酬の記録（0→N）、u_earner_follow の copyable（0→1）。
- 変更前（この scout なし）の状態：keeper 報酬の earner ノート 0 件、copyable 0 人。
