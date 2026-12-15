# cx_gnosis_predecessor_scout（Codex 作り手、2026-12-15 15:48 JST）

## なぜ
Gnosisで利益が確認された稼ぎ手の取引直前に、同じプールで歪みを生んだ取引があるか調べます。既存のプール相手探索と区別し、直前の取引順序と反対方向の交換に絞って小口の再現候補を探します。

## まねる相手（根拠）
notes/earners/gnosis-0x5f886cb3.md、稼ぎ手 0x5f886cb39071b8e28ce68440a0d309e925df6ab3、呼び出し先 0x6a000f20005980200259b80c5102003040001068、関数 selector 0xe3ead59e。u_earner_verify 判定 plausible、検証済み24時間利益5973.27 USD。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "scout_only", "reason": "unsupported_swap", "seed": "0xaa0d390b8b12984bf06ca947cb90e41d1efe6bc2c2862c03b0f0b4c10258febc", "block": 49784705, "rows": [], "seeds_examined": 1, "opposite_seeds": 0, "blocks_sampled": 0, "rpc_calls": 2, "elapsed_sec": 0.068, "sim_ok": null, "sim_net_usd": null, "calldata": null, "race": "unknown", "simulation_status": "no_own_transaction"}}

```

# Gnosis の先行 Swap 調査

## 仮説
対象は notes/earners/gnosis-0x5f886cb3.md の 0x5f886cb39071b8e28ce68440a0d309e925df6ab3。呼び出し先は 0x6a000f20005980200259b80c5102003040001068、関数は 0xe3ead59e。検証済み利益は24時間で5973.27 USD。ただし利益の原因と当方の再現性は未確認。同一プールで先行する逆方向の交換が繰り返し見つかれば、一時的な歪みを深掘りする材料になる。

## 測定方法
証拠の5取引を順に調査し、その後は確定を待ったブロックを部分抽出する。V2/V3形式のSwapをプール別に並べ、対象取引より前の最後の交換と方向、取引順、送信者、関数、イベント列を照合する。逆方向だけでは因果関係を認定しない。未確定取引は参照しない。

## 前後で比べる指標
導入前の本単位による調査済み取引は0件、逆方向を確認した取引は0件。導入後はseeds_examined、opposite_seeds、その比率、tx_gap、異なる先行送信者数、RPC回数、errorsを記録する。初期5件と追加観測分を分けて比較する。ブロックは部分抽出のため全期間の頻度へ外挿しない。

## 判定上の制約
探索専用。対象者の利益は当方の成績に含めない。自分用の取引が未確定なので機会計上は0件、sim_ok・sim_net_usd・calldataはnull。再現候補には正規トークンの全資産差分、ネイティブ残高、受取主体、少額での実行条件とガス後純益の確認が必要。本人の取引を本人のアドレスで再生して採点しない。速度競争はunknown。コードの試運転および導入後の数値測定は未実施。
