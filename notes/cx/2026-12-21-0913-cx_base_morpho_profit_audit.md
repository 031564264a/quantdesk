# cx_base_morpho_profit_audit（Codex 作り手、2026-12-21 09:13 JST）

## なぜ
Morpho Base は24時間15件で推定純益18,317,083.83ドルと突出しており、清算者別に実際の換金額を確かめる価値があります。既存の清算実行単位と重複しないよう、清算者の取引を分解して価格誤認と実現利益を切り分ける paper 専用の調査単位を作ります。

## まねる相手（根拠）
根拠(c) u_liq_missed / status/markets.json 相当の提示集計、morpho_base、清算者 0xd3461e7e5a4daf31ec3766624751c6f1ca91455e（24時間4件）、0xede45ed5091c6a41b3623083149bf7eb00038990（24時間3件）。Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb の liquidate / Liquidate。調査手順 notes/sources/nomipoyo.md。個別の証拠取引ハッシュは提示集計に含まれないため中継で取得し、確認前の利益は計上しない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "bot-tx-forensics", "sim_ok": false, "sim_net_usd": null, "calldata": null, "observations": [], "errors_detail": [], "race": "unknown", "head": 73108306, "scanned": [73106307, 73107306], "queue": 0, "cursor": 73107307, "unresolved": 0, "observed_events": 0, "distinct_txs_recent": 0, "cash_flow_events_recent": 0, "status": "waiting_for_evidence", "rpc_calls": 2}}

```

# Morpho Base の清算利益を受領書で再検証

## 仮説
u_liq_missed の24時間推定純益18,317,083.83ドルには、担保の価格誤認、不良債権、複数清算の重複集計、換金されていない担保が含まれる可能性がある。清算者2者の7件を起点に、実際に換金された資産を調べる。

## 測定方法
- Base の中継で Liquidate を清算者別に抽出する。取引ハッシュとログ位置で重複を排除する。
- 受領書と取引本体を照合し、市場ID、担保、借入、返済額、不良債権、Swap の順番、清算者の Transfer 差分、実測ガスを記録する。
- 前ブロックと現在の position、market、oracle.price を eth_call で読む。保存済みの借入総額から計算した健全度には未反映の利息や同一ブロック内の変化があり得る。
- WETH・USDC の流入、非現金資産の残留、複数清算、受取先不明を分ける。清算者単体の流入は純益に算入しない。

## 前後の比較
| 指標 | 導入前 | 導入後 |
|---|---:|---:|
| 市場の24時間清算件数 | 15 | 未測定 |
| 対象2者の清算件数 | 7 | 未測定 |
| 市場の報告純益USD | 18317083.83 | 未測定 |
| 当単位で受領書を照合した件数 | 0 | 未測定 |
| 当単位で換金と純益を確認した件数 | 0 | 未測定 |
| 当単位の実行可能な試算プラス | 0 | 未測定 |

## 結論と制約
現時点は未検証。提示資料には対象2者の証拠取引ハッシュ、個別市場ID、換金経路がない。初回は直近約2,000ブロックから順次走査するため、過去24時間の全件を復元する設計ではない。内部送金、関連アドレス全体の残高差分、資金調達方法は未確定で、フラッシュのラベルは調査対象の仮分類。既存の Morpho Base 清算実行単位との重複を避け、今回は許可された調査型に限定した。実行契約、state override による本番相当試算、intents は含めず、positive は常に0とする。ファイル参照、コマンド実行、RPC検証は行っていない。
