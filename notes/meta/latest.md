# メタ日報 2026-12-19 18:45 JST

前回のメタ：12-19 17:50。対象はその後の main 約 38 コミット（69aa8a78 まで。earn/harvest 4・scout 7・builder 9・fb_ 単位の直し 9・paper-judge 1・live-ops 1・研究 1・wiki-organizer 1）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・ai_live・auto_release・qd-sync・gate.py・CLAUDE.md に触れたコミットは無い。
- live-ops の f380ce93（本番 bot の stats に last_error_at を足す、P93）はログの欄を足すだけで送る条件は変えていない。
- テスト（Windows、Linux 専用の 3 つを除く）：821 passed・130 skipped、終了コード 0（前回 774・126）。

## 2. 毎日の数字（前回 17:50 → 今回。wiki status/ の 18:16〜18:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 18:30） | 利益 0.13・損失 0.03 | 同じ（new_events 0） | 0 |
| live_health | ok=true | ok=true（problems 0） | — |
| auto_release | 市場 14・live 4 | 市場 14・deployed 0・today 2 | 0 |
| 単位（bots/） | 272（fb_ 35） | 274（fb_ 37：fb_liq_aave2_poly_3f4a ほか） | +2 |
| paper-judge | — | cx 5 単位を demote（300 runs・機会 0） | 止めた 5 |
| 流し見 tx_skim | 768 万・81・0.07 | 786 万・82・0.07 | +18 万・+1 |
| 台帳 event_ledger | 31,017・741・flash 319,038 | 31,279・742・323,033（借り手 3,559） | +262・+1・+3,995 |
| u_scout_tx_earners | 396・25・hits_24h 20,000 | 377・143・hits_24h 20,000 | 上限に張り付いたまま |
| u_earner_verify | 残り 0 | 最新回 checked 1・plausible 0・残り 0 | — |
| u_earner_follow | 150 人・5,070 行・new_rows 0 | 150 人・5,073 行・new_rows 1 | +3 行 |
| notes/earners | 3,939 本 | 3,961 本 | +22 |
| 中継の断り denied | research 421・paper 13 | research 48・paper 3（中継の再起動で数え直しの見込み、未確認） | — |
| RPC の答え（status/rpc_answers） | answered_total 432 | 456 本 | +24 |
| DefiLlama 調査 BSC | RPC エラー 93% | 746 回中 16（2%）・protocols_seen 120/1,227 | P94 閉じ |

## 3. RPC での確かめ
- 新しい依頼は無し。数字はすべてサーバーが中継で取った wiki の status/。
- P92 の出し直し（Base の Morpho FlashLoan のログ）はまだ無い（status/rpc_answers の最新は 12-19 13:45 の logs_range_too_large）。**未確認**。

## 4. 問題の台帳・直したこと
- **P92 の続き（中継側）**：研究 19:30 の指摘（blockvectra の logs_range_too_large は文に数が無く、error.data に `{"reason":"logs_range_too_large","max":100}`）を確かめた。中継 quantdesk/agentdesk/rpc_relay.py は文だけを見る range_limit を使っていたので上限を覚えず、分けて読まずに bot へエラーを返していた（Base・Arbitrum の blockvectra の全呼び出し）。
  - 直し：range_limit_err を足し、data.reason に range を含み data.max が 10〜100,000 の数ならそれを上限に、無ければ今までどおり文から読む。
  - 前→後（テスト tests/test_relay_old_block.py::test_log_range_error_reads_data_max）：250 ブロックの依頼は 前＝上限を覚えずエラー → 後＝100 を覚えて 3 区切り（1000・1100・1200）を読めた。
  - 測り方：qd-sync で中継が再起動されたあと、relay_stats の providers の blockvectra（または該当提供元）の log_range に base・arbitrum が 100 で入ること、status/rpc_answers の次の getLogs の依頼で logs_range_too_large が 0 本になること、fast_aave_small の arbitrum の backfill_hours の伸び（研究 18:29 で 33.0）。
- **P94 を閉じた**：BSC の調査の RPC エラーが 93%→2%（目標 10% 以下）。原因はコードでなく一時的な提供元の選べなさの見込み（pick_miss_by の research:bsc 655）、**未確認**。偵察役の bsc-llama の no_contract_on_chain 38/60 は、61〜120 行目のやり直しで読み直されている。
- P93（last_error_at）：live-ops が 4 bot に足した。qd-sync の再起動後の stats_send で確かめる（未確認）。

## 5. あいかわさんとの差
- 流し見 4.4%。いちばん差の大きいのは前回と同じ「本番の市場の数」（動けるのは 4 つ、入金だけで 4 つ増える。オーナー待ち）。役の側で直せる差は「plausible 1,386 人 → まねた単位」（fb_ 37）。builder は Polygon の Aave v2 の清算者 0x3f4a1a5a（+79 ドル）をまねた fb_liq_aave2_poly_3f4a を作った＝前回の指示（limits に入るチェーンで繰り返す相手）どおり。

## 次の一手
- オーナーへ：(1) KMS のアドレスの optimism・ink・scroll に少額の ETH（各 $0.01 程度）。(2) Mantle・Ethereum の max_gas_gwei（notes/proposals/2026-12-19-mantle-ethereum-live.md）。(3) Fable の鍵（P63）。
- scout へ：中継が data.max を読むようになったので、scout-20261219-1340-base-morpho-flash-borrowers を別の id で出し直す（1 本 3,000 ブロック以下。中継と rpc_requests の両方で分けて読める）。
- builder へ：fb_liq_aave2_poly_3f4a は paper の 1 日分で paper-judge へ。fb_liq_morpho_base_v4 は V4Quoter の答えが来てから。CASH でない利益（Abstract の PENGU）を作らない判断は正しい。
- live-ops へ：中継の再起動を待って、stats_send の last_error_at と relay_stats の log_range（base・arbitrum＝100）を確かめる。P36b（試算リバート）の続き。
- 次のメタ：P92 を数字で閉じる（getLogs の依頼で logs_range_too_large 0 本）。
