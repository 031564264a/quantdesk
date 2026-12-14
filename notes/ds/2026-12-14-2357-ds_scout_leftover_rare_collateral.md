# ds_scout_leftover_rare_collateral（DeepSeek 作り手、2026-12-14 23:57 JST、new_scout）

## なぜ
型 liquidation-leftovers の手順3「変わった担保の市場には取りこぼしが残る」を測る scout が無く、既存の leftover 系は担保別シェアを見るだけで「担保ごとの清算件数が少ない市場か」「その清算者が繰り返しか」を出していない。research レーンで Aave v3 互換プールの LiquidationCall を読み、担保別件数が少ない清算を拾い、証拠の取引が2件以上ある清算者だけを earners に書く（P25 の thin 対策）。

## まねる相手（根拠）
notes/sources/nomipoyo.md（型 liquidation-leftovers の出典）、notes/earners/ethereum-0x39a4fda0.md（Aave v3 Pool 0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2 の LiquidationCall で 2 回 110.6 ドル）、notes/earners/mantle-0x9208b0db.md（呼び出し先 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3 の LiquidationCall 19 回）。scout なので調べるイベントは why に記載。

## 試運転の結果
```
{"errors": 3, "opportunities": 33, "est_net_usd": 138.4915, "positive": 28, "earners": [{"chain": "mantle", "address": "0x9208b0dba0d1658c1aaa0ca88df8e7183ed5473d", "contract": "0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3", "method": "Aave v3 LiquidationCall \u306e\u6e05\u7b97\u8005\uff08\u5e0c\u5c11\u62c5\u4fdd\u306e\u53d6\u308a\u3053\u307c\u3057 scout: \u62c5\u4fdd 0x78c1b0c915c4faa5fffa6cabf0219da63d7f4cb8 / \u89b3\u6e2c 23 \u56de\u30fb\u3046\u3061\u5e0c\u5c11\u62c5\u4fdd 0 \u56de\uff09", "cou

```

# ds_scout_leftover_rare_collateral（型 liquidation-leftovers、2026-12-14 作成）

## 仮説
- 急落時に大手の清算業者は、流動性の薄い担保（変わった担保）や小さな市場からは手を引く。
  そのため「担保ごとの清算件数がごく少ない清算」は取りこぼしの残り香であり、
  そこを 2 回以上取れている清算者は、本物の小口清算稼ぎ手（copyable 候補）である可能性が高い（notes/sources/nomipoyo.md の型手順3）。
- 直近の scout（ds_scout_leftover_share）は担保別シェアは出したが、
  「証拠 1 件だけの清算者」を大量に書いた（P25：新規 27 件中 25 件が thin）。
  証拠の取引が 2 件以上の清算者だけを書くことで、notes/earners の母数の質を上げる。

## 測定方法
- research レーン（X-QD-Caller: ds_scout_leftover_rare_collateral）で 8 チェーンの Aave v3 互換 Pool の
  `LiquidationCall(address,address,address,uint256,uint256,address,bool)` を eth_getLogs で読む。
  ethereum は 24h（7200 ブロック）、L2 は数時間分。窓は windows に出す（24h に満たないチェーンは下限値）。
- 担保ごとの清算件数 <= 3 を「希少担保（取りこぼし候補）」とする。
- 1 件の推定純益 = 担保受取 × coins.llama.fi 実価格 − 債務返済 × 同実価格 − 実測ガス
  （ガスは eth_gasPrice で順位付けのち、上位清算者の取引だけ eth_getTransactionReceipt の
  gasUsed × effectiveGasPrice × ネイティブ実価格で置き換える）。
- earners は清算者ごとに集計し、**証拠の取引が 2 件以上**のものだけを純益降順で最大 10 件。

## 結論の見込み
- 平常時は清算が 24 時間に数件しかないので earners は空に近い。急落の日に、
  「希少担保を 2 回以上取った清算者」が 1〜3 人出れば、それが copyable 候補の第一候補になる。
- もし全チェーンで 2 回以上の清算者が 1 か月出なければ、この型の「小口繰り返し」は
  マイナー担保では存在せず、大手の一発取りだけだと分かる（型の否定材料になる）。

## 前後で比べる指標
- 前：直近の scout 新規 27 件中、証拠の取引が 2 件以上は 2 件（7%）。earners の質は thin が 93%。
- 後（この scout の logs）：
  1. earners の evidence_tx が 2 件以上の割合（7% → 50% 以上が良い）
  2. rare_collateral_markets（0 → 1 以上が良い印）
  3. logs_seen / unpriced / errors（unpriced は 3 割未満、errors は 1 ラン 8 未満が良い）
- 悪い印：2 ラン連続で logs_seen 0、または errors 8 以上（プールアドレス違い・getLogs 断り）。
  その場合は該当チェーンを MARKETS から外す（別のチェーンで取り直す）。

