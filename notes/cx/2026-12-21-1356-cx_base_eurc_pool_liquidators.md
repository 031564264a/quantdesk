# cx_base_eurc_pool_liquidators（Codex 作り手、2026-12-21 13:56 JST）

## なぜ
BaseのEURC/WETH換金プールでは、清算者1人が300秒以上残った小口清算を2回取得し、合計0.0404ドルの純益を記録している。同じプールのSwapから未登録の清算市場と実際に換金まで完了した清算者を逆引きし、既存のMoonwell清算単位と重複しない候補を探す。

## まねる相手（根拠）
notes/sources/nomipoyo.md、u_liq_missed・status/markets.json の comp2_base_0x628ff6。清算者 0x82732709c04c243fb3d744be009748157cad7a45、呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、関数 selector 0x51d1ebd6、Compound互換 liquidateBorrow、Morpho flashLoan、V3 swap 0xb57bdfdb5fe848f999b45a868131a50b2ebe1755。証拠取引 0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1、0xf1e8adc0505542a9054d8a9bd8a1217147bc8b3b63d9f165818092a049b8f349。24時間4件、市場純益0.04ドル、清算者1人。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"mode": "scout", "pool": "0xb57bdfdb5fe848f999b45a868131a50b2ebe1755", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "discoveries": [], "observations": [], "rpc_calls": 8, "head": 73193020, "unsampled": 0, "range": [73192571, 73193017], "swap_count": 0, "last_error": "HTTPConnectionPool(host='127.0.0.1', port=8545): Read timed out. (read timeout=4)", "pending": 1, "cursor_gap": 2, "new_ma

```

# Base EURC/WETH 換金プールから清算者を逆引きする

## 仮説

清算者 `0x82732709c04c243fb3d744be009748157cad7a45` は、同じ借り手の小口債務を2回清算し、同一のV3プールでEURCをWETHへ換金した。この売り先を共用する別の貸付市場にも、小口清算を繰り返す相手がいる可能性がある。

## 根拠と既存単位との差

市場表の `comp2_base_0x628ff6` は24時間4件、清算者1人、市場純益0.04ドル。証拠2件の純益は0.021ドルと0.0194ドル。いずれも300秒以上残っていた。既存のMoonwell清算とEURC関連単位があるため、今回はV3プールのSwapを起点に清算イベントの発行元を逆引きする観測専用scoutとした。既知の市場は新規発見から除く。既存単位の詳細な呼び出し先一覧は提供されておらず、観測処理の完全な重複照合は未実施。

## 測定方法

15分ごとに最大450ブロックを読み、EURC売却の小さい順に受領書を確認する。証拠2件も初回の確認対象とする。Compound互換のLiquidateBorrowまたはAave互換のLiquidationCallが1件、対象方向のSwapが1件で、清算後に売却された取引だけを残す。Compound互換では両市場のunderlyingを確認する。

実行契約・清算者・送信者をまとめたTransfer差額を計算し、WETH以外の純増減、ETH送付、L1費用の欠損がある取引は利益判定から除外する。新規市場の候補は直前ブロックの健全度も取得する。内部ETH移動や関連する別契約の収支は受領書だけでは確定できないため、観測利益は参考値とする。過去の取引から競争の勝利を推定せずunknownにする。

## 前後で比べる指標

| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| 根拠市場の清算者数 | 1 | 未測定 |
| 根拠市場の清算件数 | 4 | 未測定 |
| 根拠市場の純益USD | 0.04 | 未測定 |
| 本単位の新規市場発見数 | 0 | 未測定 |
| 本単位の新規清算者数 | 0 | 未測定 |
| 証拠受領書の再確認数 | 0/2 | 未測定 |
| 同一取引の試算成功数 | 0 | 対象外 |

RPC呼び出し数、未抽出件数、未解決件数、走査の遅れも記録する。観測対象を抽出する方式なので市場全体の網羅性は保証しない。

## 結論

未測定。今回は清算実行単位ではなく、指定されたliquidation-leftovers型の探索単位である。本番契約・intentsは作らず、観測結果をpositiveや推定獲得純益に加算しない。新しい市場と利益の裏付けが得られた段階で、既存単位との重複と換金経路を再確認する。提供資料だけで作成し、コード実行・RPC接続・コンパイルは行っていない。
