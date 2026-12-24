# coverage — 世界の市場の網羅調査（独立した調査基盤）

清算と裁定が「どのチェーンの、どの市場で、実際にできるか」を、一覧だけに頼らずに調べ続ける道具。LLM は使わない。
**読むだけ。署名・送信・注文・鍵の読み取りはしない**（`tests/test_coverage.py` が機械で確かめる）。

## 既存のものとの関係（独立）
- `quantdesk`・`bots`・`live`・`runner` を import しない。それらのファイルは `report.py` が読むだけ（互換性の確認）。
- RPC は **中継（127.0.0.1:8545）を通さない**。公開の接続先へ直接聞く。理由：中継の枠は本番 bot と共有なので調査で減らさないため。中継に無いチェーンも調べるため。
- 書く先は `data/coverage/` だけ（.gitignore 済み）。`live/limits.yaml`・承認ファイル・停止スイッチには触らない。
- 見つけた市場を自動で本番に出す道は無い。出すには今までどおり、作り手 → paper → 判定役 → `live-release` を通る。

## 段（`python coverage/run.py`）
| 段 | ファイル | すること | 出力 |
|---|---|---|---|
| 発見 | `discover.py` | 一覧 8 種（ethereum-lists・chainlist・DefiLlama・CoinGecko・GeckoTerminal・Cosmos chain-registry・`seeds/nonevm.json`・ccxt）をまとめ、重複を除く。前回に無かったものを `new_found.jsonl` に残す | `chains.json`・`protocols.json`・`markets_listed.json`・`venues.json` |
| 接続 | `probe.py` | RPC・WebSocket・gRPC（TLS h2 まで）・専用 API に実際につなぐ。getLogs・試算の道具・pending が使えるかも呼んで確かめる。取引所は ccxt で板まで | `conn.json`・`conn_venues.json` |
| 清算 | `liq_scan.py` | アドレスなしの getLogs で清算イベントから市場を見つけ、契約を読んで系統・報酬・残高を確かめ、関係ない送り主からの eth_call で権限を確かめ、実際の清算の粗利とガス代を測る | `liq_scan.json` |
| 裁定 | `arb_scan.py` | スワップのイベントから池を見つけ、手数料（v2 型は実際のスワップから逆算）・流動性・スリッページを読み、往復を本物の池の試算で確かめ、影の取引として記録 | `arb_scan.json`・`shadow_arb.jsonl` |
| 取引所 | `cex_scan.py` | 取引所どうしの板の差（手数料を引く）を影の取引として記録 | `cex_scan.json`・`shadow_cex.jsonl` |
| 報告 | `report.py` | リポジトリのファイルと突き合わせて互換性・カバー率・運用コスト・ロードマップを出す | `REPORT.md`・`report.json`・`chains.csv`・`protocols.csv`・`markets.csv` |

## 判定の言葉（混ぜない）
| 言葉 | 意味 |
|---|---|
| verified | 公式の仕様・チェーンの状態・接続テスト・試算のどれかで確かめた（一覧だけでは付かない。`common.verdict` が機械で落とす） |
| unsupported（未対応） | 市場は動いているが、QuantDesk の今の型・アダプタ・接続先では扱えない。足す実装を書く |
| infeasible（実行不可能） | 仕様か試算で、外からは実行できないと分かった |
| unexplored（未調査） | まだ確かめていない |

どの判定にも `evidence`（根拠の種類・情報源・確認した日時）が付く。

## 続けて回す
- 全部：`python coverage/run.py`（1〜2 時間）。影の取引だけ：`python coverage/run.py shadow`（10〜20 分）。
- どの段も「まだ見ていないもの・古いものが先」で時間の上限まで進み、続きは次の回。
- サーバーで定期に回すなら `deploy/qd-coverage.service`・`.timer`（**置いただけで、有効にはしていない**。qd-sync も入れない。権限の無い qdbot で動かす想定）。
- 非 EVM のチェーンを足す：`seeds/nonevm.json` に 1 行（公式の文書の URL と、つなぎ方）。
- 清算の系統を足す：`liq_scan.py` の `T`（イベント）と `char_*`（読み取りと権限の試算）。池の型を足す：`arb_scan.py` の `SWAPS` と `read_pool`。
