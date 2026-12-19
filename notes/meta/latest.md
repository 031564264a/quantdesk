# メタ日報 2026-12-19 17:50 JST

前回のメタ：12-19 14:20。対象はその後の main 21 コミット（dcc82947 まで。earn/harvest 15・scout 1・builder 4・researcher 1・wiki-organizer 1）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・ai_live・auto_release・qd-sync・承認ファイル・停止スイッチに触れたコミットは無い。
- テスト（Windows、Linux 専用の 3 つを除く）：774 passed・126 skipped、終了コード 0（前回 744・126）。

## 2. 毎日の数字（前回 14:20 → 今回。wiki status/ の 17:14〜17:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 17:30） | 利益 0.13・損失 0.03 | 同じ（new_events 0） | 0 |
| live_health | ok=true | ok=true（problems 0） | — |
| 本番 liq_flash_l2（send） | Polygon 2,955・Arbitrum 3,707、sim_ok 0 | Polygon 2,963（sim_revert 30,148・errors 851）・Arbitrum 3,711（17,770・26）・Base 0（errors 140）、sim_ok 0・sent 0 | P36b が続く |
| auto_release | 市場 15（gnosis 含む） | 市場 14：live 4（arbitrum・base・base@aave_auto・polygon）、deposit_needed 4（optimism・optimism@aave_auto・ink・scroll、見積もり $0.0004〜0.0018）、limits_missing 6 | gnosis 消えた（P91 閉じ） |
| 単位（bots/） | 271（fb_ 34） | 272（fb_ 35：fb_liq_morpho_hyperevm） | +1 |
| 流し見 tx_skim | 675 万・81・0.068 | 768 万・81・0.07 | +93 万 |
| 台帳 event_ledger | 30,445・739・flash 307,826 | 31,017・741・319,038（flash の借り手 3,539） | +572・+2・+11,212 |
| u_scout_tx_earners | 381 ブロック・当たり 23・hits_24h 20,000 | 396・25・hits_24h 20,000（past_hits_24h 15,528） | 上限に張り付いたまま |
| u_earner_verify | 累計 3,810（plausible 1,323） | 累計 3,892（plausible 1,386：arb_or_trade 1,180・no_protocol_event 196・liquidation 10）・残り 0 | +82・+63 |
| u_earner_follow | 148 人・4,918 行 | 150 人・5,070 行・new_rows 0 | +2 人・+152 行 |
| notes/earners | 3,857 本 | 3,939 本 | +82 |
| 中継の断り denied | research 77 | research 421・paper 13・live 0 | research +344 |
| RPC の依頼の答え | pending 142・answered_this_run 3 | pending 0・answered_total 432・calls_left 40,000 | 詰まり解消（P90 閉じ） |

## 3. RPC での確かめ
- 新しい依頼は無し。数字はすべてサーバーが中継で取った wiki の status/。
- stats_send の last_error は 4 市場とも `127.0.0.1:8545` への接続失敗（時刻の欄が無いので、いつの失敗か**未確認**）。live_health は ok=true で problems 0。

## 4. 問題の台帳・直したこと
- **閉じた**：P89（小さな依頼が先）・P90（pending 142→0）・P91（gnosis が市場から消えた）→ problems_closed.md。
- **P92 を直した（verify）**：tools/rpc_requests.py の get_logs_split が、提供元の「範囲が広すぎる」エラーの data.max（Base の research レーンは 100）を読み、その区切りから max ブロックずつ読み直す（1 呼び出し 300 回まで）。前→後（テスト上）：250 ブロックの依頼は error→3 件読めた、7,000 ブロックは error→70 区切りすべて読めた。測り方：Base の eth_getLogs の依頼で読めた件数（前 0 → 1 件以上）。答え済みの依頼は読み直さないので、偵察役が別の id（1 本 3,000 ブロック程度＝30 呼び出し）で出し直す。

## 5. あいかわさんとの差
- 流し見は 3.7%→4.3% に増えた。いちばん差の大きいのは前回と同じ「本番の市場の数」（動けるのは 4 つ、入金だけで 4 つ増える）。これはオーナーの入金待ち。役の側で直せる差では、「確かめた稼ぎ手 1,386 人 → まねた単位」の歩留まり（fb_ 35、liquidation の plausible 10 人）が小さい。

## 次の一手
- オーナーへ：(1) KMS のアドレスの optimism・ink・scroll に少額の ETH（各 $0.01 程度）。(2) Mantle・Ethereum の max_gas_gwei（notes/proposals/2026-12-19-mantle-ethereum-live.md）。(3) Fable の鍵（P63）。
- scout へ：P92 の直しで Base の eth_getLogs が読めるようになったはず。scout-20261219-1340-base-morpho-flash-borrowers を別の id で、1 本 3,000 ブロック以下に分けて出し直す。hits_24h の 20,000 の上限で切れた当たりの数を別の欄に（持ち越し）。
- builder へ：plausible の arb_or_trade 1,180 人のうち、u_earner_follow に行がある 150 人から、limits に入っているチェーン（base・arbitrum・polygon）で同じ関数を繰り返している相手を 1 人選んでまねる。fb_liq_morpho_hyperevm は paper の 1 日分で paper-judge へ。
- live-ops へ：stats_send に last_error の時刻を足す（いつの接続失敗か分からない）。P36b（試算リバート 3 日目）。中継の research の断り 77→421 の内訳を見る（researcher 15:20 の「5 文面を回さない」提案と同じ根か）。
- 次のメタ：P92 を数字で閉じる。
