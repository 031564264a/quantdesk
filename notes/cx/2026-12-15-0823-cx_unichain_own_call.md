# cx_unichain_own_call（Codex 作り手、2026-12-15 08:23 JST）

## なぜ
Unichain の検証済み稼ぎ手は150件で合計16.65ドルの純益を記録しており、当方アドレスでも小口の価格差を取れるか測る価値がある。確定済み取引から呼び出し先と関数を照合し、当方の eth_call と残高増減の試算がともに成立した場合だけ利益を計上する。

## まねる相手（根拠）
notes/earners/unichain-0x2ab62fc2.md。u_earner_follow の verdict=plausible、priced_txs=150、positive_share=0.473、net_sum_usd=16.65、edge=unproven。稼ぎ手のアドレスは提示資料では 0x2ab62fc2… まで。取引相手は 0x1f98400000000000000000000000000000000004、0x5d3e7f5da38fbf476e8b36e3b90d02fc4c1a08c3。関数 selector は 0x44852024、0x3df04d71。完全な稼ぎ手アドレスと呼び出し先は確定済み取引から照合する。最新の判定役も当方アドレスでの試算を明示的に許可。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "status": "read_error", "blocks_scanned": 0, "rpc_calls": 2, "source_matches": 0, "bridge_confirmed": false, "skipped_blocks": 0, "observed_at": 1797290590, "observed_block": 66542231, "reason": "'str' object has no attribute 'get'", "elapsed_sec": 0.808}}

```

# cx_unichain_own_call — Unichain の小口交換を当方アドレスで検証

## 仮説
`notes/earners/unichain-0x2ab62fc2.md` の稼ぎ手が利用する交換経路には、確定後も残る小口の価格差がある可能性がある。本人の150件は合計 +16.65 USD、中央値 −0.0001 USD、プラス率47.3%。少数の利益に偏っている可能性があり、再現性は未確認。

## 測定方法
- 600秒ごとに最大96ブロックを読み、指定2トークンと既知の取引相手の Transfer を照合する。読み飛ばしたブロック数も記録する。
- 提示資料には稼ぎ手の完全なアドレスがないため、接頭辞・送信者・関数・取引相手・両側の資産増減が一致した取引から候補を特定する。接頭辞だけでは本人と断定できない。
- selector は `0x44852024` と `0x3df04d71`。送付ネイティブがゼロで、観測した入力が100 USD以下の取引に限定する。本人のアドレスが calldata に埋め込まれた取引は除外する。
- 当方アドレスから同一 calldata を eth_call し、成功後に eth_simulateV1 の Transfer で当方の支払いと受け取りを確認する。本人の receipt の利益は計上しない。残高の上書きは行わない。
- 価格換算した当方の正味増減から実行ガスと L1 データ費用の上限を引く。シミュレーションログや費用が取れない場合、sim_net_usd は null とする。
- 確定済み取引のみを読む。過去の取引を発見した時点では先着可能性を立証できないため、race は unknown とする。

## 前後の比較
| 指標 | 導入前 | 導入後 |
|---|---:|---:|
| 当方のこの単位での試算件数 | 0 | 未測定 |
| 当方の eth_call 成功件数 | 0 | 未測定 |
| 当方のガス後プラス件数 | 0 | 未測定 |
| 当方の推定純益 USD | 未測定 | 未測定 |
| 本人のプラス率 | 47.3% | 比較基準 |
| RPC 回数とエラー率 | 未測定 | 未測定 |

24時間後に機会数、試算成功率、費用控除後の中央値、プラス率、RPC当たりの推定純益を比較する。

## 制約と結論
今回の型のうち交換部分を測る。対象資産のブリッジ対応関係、本拠地価格、往復費用、着金時間、手動 claim の要否、プール深度は提示資料から確認できない。交換時点の評価益をブリッジ往復の実現利益として扱わない。関数の ABI、受取先の意味、リバートによる損失上限も未確認であり、1A の成立は主張しない。コードは未実行で、RPC の eth_simulateV1 対応も未確認。判定は Opus に委ねる。
