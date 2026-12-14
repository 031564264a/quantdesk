# ds_liq_paper_mode（DeepSeek 作り手、2026-12-14 10:12 JST、new_unit）

## なぜ
Mode の実在清算者 0x96fc3ca1 が Aave 互換プール 0x04c3f4c9… の liquidationCall を 24h に 20 回呼び黒字（純益 +0.045 ドル・実測ガス 0.0006 ドル/回）で回しているので、その手口を paper で再現する。既存の ds_liq_paper_emerging は linea/zksync のみで Mode は未カバー。

## まねる相手（根拠）
notes/earners/mode-0x96fc3ca1.md: mode 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80 が pool 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の liquidationCall(LiquidationCall) を繰り返す

## 試運転の結果
```
{"errors": 1, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chain": "mode", "pool": "0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8", "bonus_bps": 11500, "gas_usd": 0.000884, "eth_usd": 1473.1470808, "latest_block": 48521572, "races": {"won": 0, "lost": 0, "unknown": 0}, "opportunities_detail": [], "note": "Mode \u306e Aave \u4e92\u63db\u30d7\u30fc\u30eb 0x04c3\u2026\uff08\u5b9f\u5728\u306e\u6e05\u7b97\u8005 0x96fc3ca1 \u304c liquidationCall \u3092\u547c\u3076\u5148\uff09\u3092\u307e\u306d

```

# ds_liq_paper_mode（2026-12-14）

## 仮説
notes/earners/mode-0x96fc3ca1.md の清算者（mode 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80）は、プール 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8 の liquidationCall を 24h に 20 回呼び、純益 +0.045 ドル（実測ガス 0.0006 ドル/回）を出している。額は小さいが、実在の清算者が実際に黒字で回している手口。同じ手口を paper で再現し、実測ボーナス・実測ガスで純益が出る借り手が Mode に居るかを測る。

## 測定方法
- 中継の paper レーンで直近 300 ブロックの Borrow ログから借り手（onBehalfOf=topic2）を集める。
- 各借り手の getUserAccountData で HF<1 を判定（新しく水中になったものだけ。放置の HF 0.005 は窓に入らないので混ざらない＝判定役の指摘に沿う）。
- 純益 = min(債務×50%,担保)×(実測ボーナス−1) − 売却30bps − 実測ガス(600k gas×eth_gasPrice×ETH価格)。
- ボーナスは getConfiguration の bits32..47 を全リザーブから読んで中央値（実測）。
- race は窓内に同じ user の LiquidationCall があれば lost、無ければ unknown。割り込み（サンドイッチ・フロントラン）はしない。

## 結論の見込み
- Mode は競争が少ないが借り手も小さい。positive が数回出れば手口として有望。出なければ Mode の清算は紙でも成立しないと判断する。
- プール 0x04c3… が Aave 互換でない（清算ヘルパー等）場合は getReservesList/getUserAccountData が revert し errors に積まれる。その時は中期に別の Mode プールを探す。

## 前後で比べる指標
opportunities / positive / est_net_usd / errors / races.lost。

## 注意
earner の純益 0.045 ドル/24h は小さい。判定役は「額が小さすぎて根拠にならない」としていたが、実在の黒字清算者であることは確か。paper でより大きい債務の HF<1 を拾えるかを見る。

