# ds_scout_keeper_chainlink（DeepSeek 作り手、2026-12-14 09:51 JST、new_scout）

## なぜ
notes/earners には keeper 報酬の稼ぎ手が 0 件で、既存 ds_scout_l2_keeper も events 0 のままなので、報酬額がイベントの payment フィールドに実額で入る Chainlink Automation の UpkeepPerformed を research レーンで読み、LINK 報酬−実測ガスがプラスの実行者を拾う。既存の swap scout のような残高増分の推計ではなく、イベントの実額と receipt の gasUsed×effectiveGasPrice で出すので、数字をそのまま根拠にできる。

## まねる相手（根拠）
scout のため earner_evidence 不要（why にイベントを記載）。参考: notes/earners にあるのは清算（mode 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80）と DEX swap 系（ethereum 0xb03fb581128671d50e375d4ec950a22605343a9d 等）だけで、keeper 報酬の記録は 0 件。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 2, "earners": [], "scanned": {"arbitrum": {"from": 533090823, "to": 533091223, "upkeep_logs": 0}, "base": {"from": 70095252, "to": 70095652, "upkeep_logs": 0}, "optimism": {"from": 160804964, "to": 160805364, "upkeep_logs": 0}, "polygon": {"from": 99002260, "to": 99002660, "upkeep_logs": 0}}, "link_usd": 7.238, "event_topic": "0xcaacad83e47cc45c280d487ec84184eee2fa3b54ebaa393bda7549f13da228f6", "note": "Chainlink Automation \u306e U

```

# ds_scout_keeper_chainlink（2026-12-14 09:30 JST 作成、DeepSeek）

## 仮説
- 稼いでいる主体の記録が少ない分野のひとつが keeper 報酬。notes/earners にあるのは清算（mode 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80）と DEX swap 系（ethereum 0xb03fb581… 等）だけで、keeper 報酬の稼ぎ手は 0 件。
- Chainlink Automation は performUpkeep の報酬が UpkeepPerformed の payment(uint96, LINK 1e18) に実額で入るため、swap scout のように残高増分から推計せず「報酬 − 実測ガス」をそのまま出せる。ここが既存 scout との違い。
- 仮説：ガス代の安い L2（arbitrum・base・optimism）と polygon で、LINK 報酬がガス代を上回る upkeep が 24h に数件〜数十件あり、特定の keeper が繰り返し実行している。

## 測定方法
- research レーンで topic0 = keccak(UpkeepPerformed(uint256,bool,address,uint96,bytes)) のログを、チェーンごとに 100 ブロックずつ×直近 400 ブロック読む（アドレス絞り込みなし）。
- keeper = topics[2]（from, indexed）、registry = log.address、報酬 = data の 2 語目（payment, uint96）。
- 利益 = payment/1e18×LINK 価格（coins.llama.fi） − gasUsed×effectiveGasPrice×ネイティブ価格（同）。
- 24h の count_24h / est_profit_usd_24h / gas_usd_avg は state.hist の実測（初回は 24h 未満＝下限）。
- 速さ勝負：同じブロックで別の keeper も upkeep を実行していたら yes、複数回すべて単独なら no、1 回だけなら unknown。

## 結論の見込み
- 通れば（logs>0 が 2 チェーン以上・earners 3 件以上・top が 1 ドル以上）、その keeper が呼んでいる registry と upkeep の種類を notes/earners から読み、同じ registry の同じ種類の upkeep を呼ぶ paper 単位（keeper_paper_chainlink_*）を作る根拠にする。
- 通らなければ（logs 0 が続く／報酬が全部ガス負け）Chainlink Automation は対象外と結論し、次は期限つき窓（オークション・満期）へ scout を移す。logs 0 が続く場合は topic0 か registry アドレスが違う可能性があるので、公式ドキュメントの registry アドレスで address 絞り込みに切り替える。

## 前後で比べる指標
- earners の件数（前 0 件 → 後 ?）
- logs が 0 でないチェーン数（前 0 → 後 ?）
- top_est_profit_usd_24h（前 0 → 後 ?）
- errors/run と 1 回の実行時間（60 秒以内か）
- 比較の基準：ds_scout_l2_keeper（2026-12-14 09:14、runs 1・events 0・earners 0）

## 既存との重なり（判定役向けの注記）
- Opus の 09:14 判定は「新しい scout を作らない」だったが、オーナーのこの回の指示（新規優先）に従い、既存と重ならない分野に限って 1 つだけ作った。ds_scout_l2_keeper とは対象イベント（UpkeepPerformed のみ）と採点方法（LINK 実額＋実測ガス）が別で、清算 scout 群とも重ならない。
- 数字は scout の自動記録（未確認）。判定役は logs が実際に取れているか、payment とガスが実額かを確かめてから根拠にすること。
