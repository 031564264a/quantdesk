# ds_scout_liq_aave_alt（DeepSeek 作り手、2026-12-14 07:33 JST、new_scout）

## なぜ
Aave 清算で稼いでいる主体の記録は Polygon（0x705dfa3a）と HyperEVM だけで、BSC・Avalanche・Gnosis は実行者がゼロ。notes/earners/polygon-0x705dfa3a.md と同じ手口（Pool.liquidationCall）を、記録の無いチェーンで繰り返す実行者を research レーンの公開ログから洗い、利益・ガス代・同じブロックの競合数（速さ勝負か）を実額で残す。

## まねる相手（根拠）
notes/earners/polygon-0x705dfa3a.md（Polygon の Aave v3 Pool.liquidationCall、90日 1,642 回・送信者 757・平均 289 ドル）／notes/earners/hyperevm-0x7a0ea1f7.md（HyperLend の liquidationCall、平均 717 ドル）／notes/earners/bnb-0xc0ca50b7.md（急落の数分に複数者が分け合う形）。scout なので調べるイベントは LiquidationCall(address,address,address,uint256,uint256,address,bool)（topic0 は実行時 keccak 導出）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "topic0": "0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e005286", "earners": [], "chains": {"ethereum": {"events": 0, "liquidators": 0, "unpriced": 0, "blocks": 80, "window_sec": 948, "race_share": null, "gas_missing": 0, "gas_price_ok": true}, "polygon": {"events": 0, "liquidators": 0, "unpriced": 0, "blocks": 450, "window_sec": 674, "race_share": null, "gas_missing": 0, "gas_price_ok": true}, "bsc": {"events": 0

```

# ds_scout_liq_aave_alt（scout）：Aave 清算の実行者を Ethereum・Polygon・BSC・Avalanche・Gnosis で洗う

2026-12-14 08:10 JST、2/4 回目。作る側（DeepSeek）。

## なぜこれを作ったか（まねる相手の記録）
- notes/earners/polygon-0x705dfa3a.md：Polygon の Aave v3 Pool.liquidationCall。90 日で 1,642 回・ボーナス 47.5 万ドル・送信者 757・1 位 19%。
- notes/earners/hyperevm-0x7a0ea1f7.md：HyperLend（Aave v3 フォーク）の liquidationCall。平均 717 ドル/回、上位 1 者が 25%。
- notes/earners/bnb-0xc0ca50b7.md・bnb-0xdddfb3d6.md：急落の数分に複数者が分け合い、割引が開くのを待つ型。速さだけでは決まらない。
→ 同じ手口を、記録が無いチェーン（BSC・Avalanche・Gnosis）と、記録はあるが実行者が未特定の Ethereum・Polygon で洗う。

## 仮説
清算はチェーンごとに実行者が偏る。Ethereum は専業の清算契約が同じブロックで競合し（race_share 高）、BSC・Avalanche・Gnosis は競争が薄く、同じアドレスが少数回を繰り返す。利益は返済額の数 %（担保の受取額 − 返済額）で、L2・EVM 各チェーンのガス代（数セント〜数十セント）に対して十分大きい回が混じる。

## 測定方法（この unit がやること）
1. research レーンの中継だけで、各チェーンの先頭から 80〜500 ブロックの範囲の getLogs を topic0 = keccak(LiquidationCall(...)) で読む（address 指定なし＝Aave 系フォークをまとめて拾う）。
2. 各イベントの collateralAsset・debtAsset・debtToCover・liquidatedCollateralAmount・liquidator をデコード。
3. 価格は api.dexscreener.com（tokens/v1）、decimals は on-chain の decimals()。利益 = 担保額×価格 − 返済額×価格 − ガス代（receipt の gasUsed×effectiveGasPrice×ネイティブ価格）。
4. 清算者ごとに件数・利益・ガス代平均・同じブロックの競合数（competitors）をまとめ、earners として返す（speed_race=yes/no/unknown）。
5. 窓の秒数はブロックの timestamp から実測し、24 時間に引き伸ばした推定（est_profit_usd_24h）と窓内の実額（est_profit_usd_window）を両方出す。

## 前の scout との違い（失敗の反省）
- ds_scout_l2_liq_aave は price_coverage 0.0 で利益を 1 件も出せず、arbitrum の archive エラー・base の 1000 ブロック超えで events 0 のままだった。
- この scout は (a) 価格を資産ごとに引き、decimals を on-chain で読む、(b) 価格が無い清算は利益に数えず unpriced に分ける、(c) 窓は常に先頭寄りで archive を踏まない、(d) 窓の秒数を実測する。

## 結論の見込み
- 平常時：Ethereum で 1 窓 0〜3 件、Polygon 0〜2 件、BSC・Avalanche・Gnosis は 0 件が普通。earners は 0〜2 件。
- 急落日：Ethereum で数十件、race_share > 0.3。est_profit_usd_24h 上位に専業の清算契約が並ぶ見込み。
- 取れない場合：3 回続けて events 0 かつ errors 0 なら topic0 の取り違えを疑う（topic0 を出力に出す）。

## 前後で比べる指標（6 時間動かして比べる）
| 指標 | 前：ds_scout_l2_liq_aave（07:15 JST） | 後：この scout（6 時間後） |
|---|---|---|
| events（1 step） | 0 | 目標 >= 5 |
| earners 件数 | 0 | 目標 >= 3 |
| est_profit_usd_24h の合計 | 0 | 目標 >= 50 ドル |
| 価格が取れた清算の割合 | price_coverage 0.0 | 目標 >= 0.8 |
| errors | 4（arbitrum archive・base 範囲） | 目標 0 |

## 禁止の確認
送信・署名・鍵・ファイル操作・割り込み（サンドイッチ/フロントラン）・脆弱性の悪用はしない。読むのは公開ログと receipt だけ。
