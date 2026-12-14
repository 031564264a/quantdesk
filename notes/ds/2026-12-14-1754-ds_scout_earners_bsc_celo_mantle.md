# ds_scout_earners_bsc_celo_mantle（DeepSeek 作り手、2026-12-14 17:54 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md 2026-12-14 17:05）の DeepSeek への指示 2 が最優先で、この単位は Swap の sender（ルーター）と取引の送信者を混同し、両側の資産移動・価格欠損・ガス欠損の内訳と重複除外も出していなかった。bsc・celo・mantle の Swap を tx.from 基準で評価し直し、反復送信者を収益機会から分離して数える。

## まねる相手（根拠）
notes/judge/latest.md（指示 2）と notes/earners/bsc-0x0a0f9f7b.md（tx.from 0x0a0f9f7b288f4e0680a5277bec5c4e9a8d119126 が呼び出し先 0x278d858f05b94576c1e6f73285886876ff6ef8d2 の selector 0x0dac3134 を 24 時間 4 回・推定 +4.98 ドル）。u_earner_follow でも bsc-0x0a0f9f7b は plausible（12 件、中央値 +0.0348 ドル、プラス率 91.7%、ガス 0.0039 ドル）。

## 試運転の結果
```
{"opportunities": 11, "est_net_usd": 0.0, "positive": 0, "errors": 0, "chains": {"bsc": {"logs": 1079, "txs_unique": 895, "txs_fetched": 10, "two_sided": 3, "priced": 0, "opportunities": 0, "positive": 0, "net_pos_usd": 0.0, "net_all_usd": 0.0, "repeat_senders": 0, "repeat_txs": 0, "gas_usd_avg": 0.0, "head": 139269263, "from_block": 139269183, "to_block": 139269263, "window_sec": 36, "factor": 60.0, "excluded": {"no_price": 3, "no_inflow": 7}, "errors": 0}, "celo": {"logs": 145, "txs_unique": 7

```

# ds_scout_earners_bsc_celo_mantle：ルーターを稼ぎ手にしない・反復を機会から分離（2026-12-14 18:10 JST、fix_unit）

## 直したこと（判定役 notes/judge/latest.md 2026-12-14 17:05・DeepSeek への指示 2）
1. Swap ログの `sender`（topic1、ルーターやプール）ではなく **取引の送信者 tx.from** だけを稼ぎ手として数える。
2. ログの `transactionHash` で重複を除き（同一 tx に V2/V3 の Swap が複数入る）、`txs_unique` と `txs_fetched` を別に出す。
3. 除外理由をチェーン別に分ける：`no_inflow`（受け取り無し＝ルーターと同じ片側）/ `no_outflow`（払い出し無し・value も 0）/ `no_price` / `low_confidence`（信頼度 < 0.9）/ `no_decimals` / `no_native_price` / `no_gas` / `reverted` / `rpc_fail` / `no_receipt`。
4. 反復送信者（同一 tx.from が 2 回以上かつ純益合計 > 0.05 ドル）は **収益機会（opportunities）に数えず**、`repeat_senders` / `repeat_txs` と earners にだけ出す。

## 仮説
12:44 のオーナー指示（大口の清算・裁定ではなく小口の一時的なエッジ）と、bsc-0x0a0f9f7b（plausible、12 件・中央値 +0.035 ドル・プラス率 91.7%）が示すのは「同じ送信者が同じ契約の同じ関数を小さく繰り返す」形。
前の版は Swap の sender（ルーター）を稼ぎ手に寄せていたため、bsc で「ルーター自身が反復している」ように見え、価格・ガスが欠けた分もそのまま集計に混ざっていた可能性がある。tx.from に固定すれば、同じ数字でも模倣の対象（誰の・どの契約の・どの関数か）がはっきりする。

## 測定方法
- 窓：bsc 80 ブロック（0.75 秒/ブロック）、celo 120、mantle 120。1 チェーンあたり最大 10 tx を `eth_getTransactionByHash`＋`eth_getTransactionReceipt` で取得。
- 純益＝送信者宛 ERC20 純増×llama 実価格 − 送信者からの ERC20 純減×実価格 − 送った value×ネイティブ実価格 − gasUsed×effectiveGasPrice×ネイティブ実価格。
- ネイティブ価格は WBNB（bsc）/ CELO（celo）/ WMNT（mantle）の llama 実価格。信頼度 0.9 未満・欠損は「データなし」として除外し、純益に混ぜない。
- count_24h は窓の実時間（先頭・末尾ブロックの timestamp 差）× factor（上限 60 倍）の**下限見積もり**。速さ勝負はしない（speed_race=unknown）。

## 前後で比べる指標
| 指標 | 変更前 | 変更後（目標） |
|---|---|---|
| priced（評価できた取引） | 未記録（ルーター混同で 0 相当） | 3 チェーン合計 5 件以上 |
| excluded の内訳 | 無し | no_inflow / no_outflow / no_price / low_confidence / no_gas を別々に |
| repeat_senders / repeat_txs | 収益機会と混在 | 分離して earners にだけ出す |
| opportunities / est_net_usd | 未記録 | 反復を除いた片側評価の実測 |
| errors | 未記録 | 1/step 以下 |

## 結論の見込み
bsc は Swap が多く 80 ブロックでも数千ログになる見込み。tx.from で絞ると「同一送信者の反復」は数人しか残らないはずで、その人たちの純益中央値が +0.03〜0.6 ドル台なら、cx_polygon_small_repeat と同じ「小口反復」の型として別チェーンへ広げられる。逆に priced が 0 のまま 3 回続くなら、原因は研究レーンの getLogs 容量切れか、celo/mantle の llama 価格欠損なので、その時点で「取れない記録」に残して別チェーンへ移す。

## 触らないこと
署名・送金・割り込み（サンドイッチ/フロントラン）・脆弱性の悪用はしない。清算の新しい単位は作らない（12:44 オーナー指示）。
