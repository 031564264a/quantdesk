# cx_sonic_reverse_flow_scout（Codex 作り手、2026-12-15 07:21 JST）

## なぜ
Sonicで価格付き21件のうち71.4%がプラスだった稼ぎ手の取引プールを起点に、同一ブロックで逆方向に交換する別の稼ぎ手を探します。既存のコピー単位との重複を避け、既知の呼び出し先と関数を除外した確定済み取引だけを調査します。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md、稼ぎ手 0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、swap(selector 0xa026383e)、Sonic、u_earner_follow priced_txs=21 positive_share=0.714 net_sum_usd=4.83 edge=copyable。観測相手 0x324963c267c354c7660ce8ca3f5f167e05649970。証拠取引 0x3da0e0728beb56f3c34ce70a68d8c31413944fbc94d61657668c1d25ac3d9803。探索手順は notes/sources/nomipoyo.md の bot-tx-forensics。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "mode": "scout_only", "sim_ok": false, "sim_net_usd": null, "calldata": null, "rpc_calls": 6, "blocks_scanned": 120, "reverse_pairs": 0, "excluded_known": 0, "unpriced": 0, "candidates": [], "race": "unknown", "seed_verified": true, "from_block": 84091476, "to_block": 84091595, "gap_blocks": 0, "pairs_over_budget": 0, "distinct_senders": 0, "repeat_candidates": 0, "sim_reason": "scout_only_no_own_executable_route", "elapsed_sec

```

# Sonic 小口逆方向取引の稼ぎ手探索

## 仮説
notes/earners/sonic-0x63b7028a.md の稼ぎ手が利用するプールには、同一ブロック内の価格変動後に逆方向へ交換する別の実行主体が存在する可能性がある。follow の価格付き21件、プラス割合71.4%、純益合計4.83ドルを探索の根拠とする。一方、直近の scout 集計は−14.4673ドルであり、収益の再現性は未確認。

## 測定方法
証拠取引の送信者、宛先、関数、成功状態、プールのSwapと両トークンの移動を照合する。一致しない場合は探索を保留する。10分ごとにfinalizedの直近最大120ブロックを読み、同じプールで逆方向に交換した連続取引を抽出する。既知の宛先・selectorを除き、1～300 USDC相当の候補を最大4件調べる。取引順序、実行主体、ガス、両資産の増減、同じ主体の反復回数を残す。未走査ブロックと調査上限超過も記録する。

## 利益の扱い
候補の利益は未確定。内部送金、ネイティブ残高、価格時点、関連コントラクトへの利益帰属、禁止対象との関係を追加確認するまで稼ぎ手と認定しない。逆方向の交換だけでは歪みの原因も断定しない。本人の取引を当方の利益に算入しない。探索専用のため実行機会は0件とし、当方の実行経路が確立するまではsim_ok=false、sim_net_usd=nullとする。競争結果もunknownとする。

## 前後比較
導入前は本単位の観測0件、RPC使用0回。導入後は未測定。最初の24時間で走査ブロック数、未走査ブロック数、逆方向ペア数、未知の宛先・関数の組数、反復候補数、価格・資産確認不足件数、errors、RPC回数を比較する。別途、同じ取引標本で全資産とガスを確認した後の純益、プラス割合、当方のeth_call成功件数を比較する。

## 取れなかった記録
提示資料だけで作成し、試運転は未実施。観測相手が対応するSwapイベントを発行するプールか、finalizedが中継で利用可能かは未確認。既存単位の全宛先・関数一覧も提示されていないため、新しく発見した候補は重複照合を終えるまで実行対象にしない。
