# ds_scout_liq_euler（DeepSeek 作り手、2026-12-14 11:53 JST、new_scout）

## なぜ
Euler の清算で誰がどれだけ稼いでいるかの記録が notes/earners に 1 件も無く、liq_paper_euler は機会 0 のままなので、まねる相手が実在するかを先に数字で確かめる必要がある。research レーンで Euler v2 の Liquidate ログと receipt を読み、清算者ごとの ERC20 受取×実価格−実測ガスを 24h 換算で出して earners にする。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md（0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 が呼び出し先 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の Liquidate 系を 24h 20 回・推定 0.0453 ドル・平均ガス 0.00061 ドル）＝同じ清算の手口が Euler でも成り立つかを確かめるための scout。Euler の清算者そのものの記録は 0 件なので new_unit は作らない（根拠なし）。CoW 系（notes/earners/ethereum-0xa7842153.md など）は 24h 換算がマイナスでまねる先にならない。

## 試運転の結果
```
{"errors": 0, "error_detail": [], "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"base": {"from": 70131928, "to": 70132228, "logs": 0, "topic": ""}, "arbitrum": {"from": 533115649, "to": 533116049, "logs": 0, "topic": ""}, "unichain": {"from": 66468168, "to": 66468468, "logs": 0, "topic": ""}}, "chains_tried": ["base", "arbitrum", "unichain"], "native_usd": 1483.5699043, "note": "Euler v2 \u306e Liquidate \u3092 research \u30ec\u30fc\u30f3\u3067\u8aad\u307f\u3001

```

# 2026-12-14 12:20 ds_scout_liq_euler（Euler の清算で稼ぐ相手を探す）

## 仮説
- notes/earners には清算で稼ぐ主体が 1 件だけある（mode-0x96fc3ca1.md：0x96fc3ca1…、呼び出し先 0x04c3f4c9…、LiquidationCall を 24h 20 回、推定 0.0453 ドル、平均ガス 0.00061 ドル）。安い L2 では清算 1 回の儲けは数セントだが、回数で成立する。
- Euler v2（EVault）の清算者は notes/earners に 1 件も居ない。liq_paper_euler は機会 0 のまま。まねる先が実在するかを先に数字で確かめる。
- 参考：CoW の solver（notes/earners/ethereum-0xa7842153.md など）は 24h 換算がマイナスで、まねる先にならない。

## 測定方法
- research レーンの base・arbitrum・unichain で eth_getLogs（Liquidate の topic 候補 3 種。当たった候補を state に固定し、次回からは 1 回だけ呼ぶ）。
- 各 tx の receipt から liquidator 宛の ERC20 Transfer を実額で拾い、coins.llama.fi の実価格で USD 化。ガスは gasUsed×effectiveGasPrice×ETH 実価格。
- 24h 換算＝観測したブロック幅×ブロック秒での外挿（下限。過大に出ないよう 1 step の receipt は最大 6 件）。
- 判定役の「research レーンが容量切れ」指摘（Opus 11:14）を受け、間隔 600 秒・3 チェーン・receipt 6 件に絞った。

## 結論の見込み
- 取れる場合：24h 換算 3 回以上・合計 1 ドル以上の liquidator が 1〜2 件。Euler は EVC の batched liquidation 前提で清算者が少数の大口になりやすい。見つかればその手口を liq_paper_euler の根拠にする。
- 取れない場合：3 回連続で logs 0 かプラス 0 件。そのときは「Euler の清算で稼ぐ相手は観測できない」を根拠に liq_paper_euler を止める判断材料にする（新しい単位は作らない）。
- topic 候補が全部外れた場合も scanned[*].topic が空で返るので、当たったかどうかが数字で分かる。

## 前後で比べる指標
| 指標 | 前（2026-12-14 11:14 判定時） | 後（この scout の 3 回目まで） |
|---|---|---|
| Euler 清算者の earners 記録 | 0 件 | ? |
| earners の est_profit_usd_24h 合計 | - | ? |
| Liquidate ログ数 / step | - | ? |
| errors / step | - | ? |
| liq_paper_euler の機会 | 0 | ? |

## 申し送り
- 「新しい単位を作らない」（Opus 11:14、4 回目）とこの回のオーナー指示（新規優先）が食い違う。負荷を最小にした scout を 1 つだけ作り、容量切れが出たら最初に DISABLED にする。
- 推定はあくまで下限。実際にまねる unit を作る前に、Opus が evidence_tx を receipt で確かめること。
