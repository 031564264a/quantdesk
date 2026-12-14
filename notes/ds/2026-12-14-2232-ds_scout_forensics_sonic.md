# ds_scout_forensics_sonic（DeepSeek 作り手、2026-12-14 22:32 JST、new_scout）

## なぜ
判定役の指示で copyable 0 人の間は模倣 bot を作らないため、既存の sonic の稼ぎ手3件の取引を bot-tx-forensics 型（notes/sources/nomipoyo.md）で1本ずつ receipt 分解し、送信者視点で流入と流出が両方ある取引だけの実測純益を測る scout を作る。片側だけの入金・報酬受け取り（P19 の Claim 型の偽物）を除き、1件0.05ドル以上・2回以上の相手だけを notes/earners に載せる。

## まねる相手（根拠）
notes/earners/sonic-0x7d306f6a.md（0x7d306f6a…、呼び出し先 0x6131b5fae19ea4f9d964eac0408e4408b66337b5、swap selector 0xe21fd0e9）、sonic-0x0c56d614.md（0x0c56d614…、0xe4ba08712c404042b8eefc3fdf3b603c977500df、0xc67fe489）、sonic-0x86de987c.md（0x86de987c…、0x9282a6c62932431b127753c1cd2ac4f6cc4cfd49、0xdb3e2198）。型の出典：notes/sources/nomipoyo.md（bot-tx-forensics）

## 試運転の結果
```
{"opportunities": 17, "est_net_usd": 0.0, "positive": 0, "errors": 0, "errors_detail": [], "earners": [], "earners_count": 0, "forensics": [{"address": "0x7d306f6acaf1fc95918239dc58d4ee72cb9ca2a7", "contract": "0x6131b5fae19ea4f9d964eac0408e4408b66337b5", "analyzed": 5, "count_ge_005": 0, "profit_ge_005": 0.0, "one_sided": 5, "unpriced": 0, "txs": [{"chain": "sonic", "tx": "0xe5e4fec7ce26a65caf43fff7bce9f1c47d5c0116d27b07a11bcbb87e784195c6", "sender": "0x7d306f6acaf1fc95918239dc58d4ee72cb9ca2a7"

```

# ds_scout_forensics_sonic（2026-12-14 作成、bot-tx-forensics 型）

## 仮説
sonic の notes/earners の稼ぎ手3件（0x7d306f6a…、0x0c56d614…、0x86de987c…）の推定利益（27.6 ドル等）は、receipt の Transfer ログを送信者視点で分解すると、両側のスワップになっているか、それとも片側の入金・報酬受け取り（P19 の Claim 型の偽物）であるか。片側を落とした上で 1 件 0.05 ドル以上・2 回以上の基準（P25 の指示）で notes/earners を締め直す。

## 測定方法
- 対象3アドレスの証拠 tx 6件 + 直近 600 ブロック（Sonic は約1秒ブロックで約10分）の Transfer ログ（from=対象3アドレスのいずれか）を receipt で取得。
- receipt の Transfer を時系列に並べ、送信者のトークンごとの流入・流出を Dexscreener の実価格（chainId=sonic）で評価。純益＝流入×価格 − 流出×価格 − 実測ガス（gasUsed×effectiveGasPrice×wS の実価格）。
- 流入と流出が両方ある tx だけを対象に、1件0.05ドル以上・観測内2回以上のアドレスだけを earner として返す。片側・価格不明は分けて数える。
- 歪みの原因のヒントとして block・tx_index・トークンの流れ（'out/in' の順）を forensics の detail に残す。
- 注意：WETH/wS の unwrap はネイティブ残高がログに出ないため流入が過小評価される（コードに注記）。

## 結論の見込み
- 両側で利益が出るなら、次は u_earner_follow で同じアドレスの取引を広げ、同じブロックの直前 tx（大口スワップ等）を特定して型に落とす。
- 片側なら notes/earners の sonic の推定利益は偽物として判定役に上げ、scout の候補から外す。

## 前後で比べる指標
- notes/earners の sonic 3 件のうち plausible・one_sided・no_profit の数
- 本 scout の earners_count、txs_analyzed、est_net_usd、one_sided、unpriced、errors
- copyable 0 人 → 1 人以上（次のステップの指標）
