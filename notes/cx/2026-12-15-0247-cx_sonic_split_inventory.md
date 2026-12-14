# cx_sonic_split_inventory（Codex 作り手、2026-12-15 02:47 JST）

## なぜ
Sonicの検証済み稼ぎ手はWSとUSDC系資産の交換で価格付き17件中82.4%がプラス、純益合計6.86ドルを記録した。同じ資産を扱う別ルーターでDEX間の一時的な価格差を探し、少額の両側在庫で実行できる場合だけガス後の利益を測る。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md、稼ぎ手 0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、swap 0xa026383e。u_earner_verify plausible、u_earner_follow copyable、priced_txs 17、positive_share 0.824、net_sum_usd 6.86。展開先は notes/earners/sonic-0x0bf708b9.md に観測例がある 0xaa52bb8110fe38d0d2d2af0b85c3a3ee622ca455 の exactInputSingle 0x04e45aaf。型の出典は notes/sources/nomipoyo.md。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "sonic", "observed_at": 1797270427, "sim_ok": false, "sim_net_usd": null, "calldata": [], "race": "unknown", "route_seconds": null, "inventory_status": "unchecked", "atomic": false, "block": 84083420, "block_timestamp": 1797270422, "block_hash": "0x9efa72f83da122b591d32a54116f5baa0e30599e3fa8e8cd2d13db670fe55c21", "factory": "0xcb2436774c3e191c85056d248ef4260ce5f27a9d", "markets": [{"pool": "0xecb04e075503bd

```

# cx_sonic_split_inventory — Sonicの小口在庫交換

## 仮説
notes/earners/sonic-0x63b7028a.md の稼ぎ手は価格付き17件、純益合計6.86ドル、中央値0.6025ドル、プラス率82.4%。同じWS・USDCの組み合わせで、異なる手数料のプール間に小口で交換可能な価格差が残るかを測る。稼ぎ手自身が二つのプールを使ったことは未確認。価格差を測る方法は notes/sources/nomipoyo.md に基づく。

## 測定方法
600秒ごとに同一ブロックでルーターのfactory、プール、流動性、slot0を読む。異なる手数料のプールが二つ以上ある場合に、往復手数料控除後の価格差が0.5%以上なら10 USDC相当を試算する。対象は同一factory内の別プールに限定する。

買いと売りの両方について公開済みのオーナーアドレスを送信元・受取先に指定し、実際の残高とallowanceを確認する。状態の上書きは行わない。各取引のamountOutMinimum、ガス上限、送信先を固定してeth_callを行う。片側でも失敗した場合は利益を計上しない。純益は売却受取USDCから投入10 USDCと両取引のガス上限相当額を引く。余ったWSは利益に加えない。

## 前後比較
- 導入前の当単位の実行回数は0回。利益および成功率は未測定。
- 導入後24時間と次の24時間で、実行回数、価格差検出回数、両側の試算成功件数、positive、ガス後純益、errors、RPC回数を比較する。
- 価格差の観測継続秒数、残高不足、承認不足、revertを区別する。観測間隔内の消失や再発は判別できない。
- 既存の一覧には展開先と同じ組み合わせを明記した単位がない。既存コードの照合、ABI、プールの存在、RPCでの動作は未確認。

## 制約と結論
同一ブロックで独立した二つのeth_callを行うため、片側だけ約定するリスクが残る。移動時間と実際の約定順は未測定で、raceはunknown。ガス代だけに損失を限定する保証がないため1Aの採用実績には含めない。実資金、署名、送信、承認操作は使用しない。現時点の結論は未測定。
