# cx_soneium_thin_cycle_scout（Codex 作り手、2026-12-15 16:22 JST）

## なぜ
BSCで確認された薄いプールの逆方向SwapをSoneiumに展開し、別プールで元の資産へ戻した取引に絞って稼ぎ手を探す。既存の複数チェーン探索と区別し、価格の復元時間と往復経路、送信者の全ERC20増減を照合して小口の利益が残った事例を測る。

## まねる相手（根拠）
notes/earners/bsc-0x306cd1b6.md、稼ぎ手 0x306cd1b67f53b3ec51dabe461c1b7c219a951a3c、呼び出し先 0xafce9b3e024bbcfa878fd0d2381bf9f50d98dfdc、u_earner_follow記録の関数セレクタ 0x27772d13・0xa5fdd7f6、verdict=plausible。価格付き19件、positive_share=0.263、純益合計24.61 USDのため収益性は未確定。今回の型はnotes/sources/nomipoyo.mdのthin-pool-backrun。Soneiumでは確定済みのV2 Swap・Syncイベントから別の呼び出し先と関数を探索する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "soneium", "mode": "historical_scout", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "samples": [], "pools": [], "head": 32092285, "from_block": 32092160, "to_block": 32092279, "skipped_blocks": 0, "observed_blocks": 120, "candidate_count": 0, "competitor_eoas_observed": 0, "inspected_transactions": 0, "uninspected_candidates": 0, "status": "scanned", "rpc_calls": 2, "errors": 0,

```

# Soneiumの薄いプールで往復を完結した稼ぎ手の探索

## 仮説
BSCの `bsc-0x306cd1b6.md` で確認された逆方向Swapのうち、別プールで同じ資産に戻せる事例がSoneiumにも存在する。元の稼ぎ手は価格付き19件、プラス26.3%、純益合計24.61ドル、中央値−0.726ドル。継続的な収益性は未確認。

## 測定方法
- 900秒ごとに最新から6ブロック離した最大180ブロックを標本として読む。飛ばしたブロック数を記録する。
- V2のSyncとSwapから取引前後の準備金比率を再構成する。入力が準備金の1%以上で価格変化が3%以上の事例を抽出する。
- 同じプールの逆方向取引を4ブロック以内で探し、歪みが当初の25%以下に縮小するまでのブロック数を測る。
- 別プールを使った同一ペアの往復2本に限定し、中間資産の数量と送信者の全ERC20純増減を照合する。ネイティブ送付、直接のmint、未評価資産、L1手数料欠落は収益集計から除く。
- 時点価格と実測ガスで過去の送信者の純益を算出する。投入額300ドル以下に限定し、取引順序・呼び出し先・セレクタを保存する。

## 前後比較
| 指標 | 導入前 | 導入後 |
|---|---:|---:|
| 本単位の観測ブロック数 | 0 | 未測定 |
| 価格変化3%以上の件数 | 0 | 未測定 |
| 4ブロック以内の逆方向取引数 | 0 | 未測定 |
| 往復経路の確認数 | 0 | 未測定 |
| 小口の送信者純益確認数 | 0 | 未測定 |
| 競合EOA数 | 0 | 未測定 |
| 当方のsim_ok件数 | 0 | 0（探索専用） |

24時間後に観測1,000ブロック当たりの歪み件数、復元ブロック数の中央値、確認済み送信者数、確認1件当たりのRPC回数を比較する。

## 判定上の注意
探索専用のため、過去の送信者の利益は当方の機会・推定純益に加算しない。本人の取引を本人のアドレスで再生しない。当方の実行経路は未確定であり、取引シミュレーションは未実施、sim_ok=false、sim_net_usd=null、勝敗はunknownとする。ERC20ログだけでは内部のネイティブ資産移動や事前在庫を完全に検証できないため、発見した相手は追加検証の候補に限る。提示材料だけで作成しており、実行試験と既存scoutの内部実装との照合は未実施。
