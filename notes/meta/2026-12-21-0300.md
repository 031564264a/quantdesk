# メタ日報 2026-12-21 03:00 JST

前回のメタ：12-21 02:30。対象はその後の main 17 コミット（92595a5dd まで。scout 4 回・earn/harvest 5 回・builder 4 回（fb_arb_sdai_cycle_gnosis の直し）・live-ops 02:05・paper-judge・整理 02:40）。

## 1. コミットの点検
- 戻したもの：なし。
- コードの変更：fb_arb_sdai_cycle_gnosis（import は time・requests、RPC は 127.0.0.1:8545/paper/gnosis、自己完結）と、live-ops の中継の数え方（rpc_relay.py に denied_by_method・denied_last を足すだけ、挙動は変えない）。
- live/・.claude/・limits.yaml・承認ファイル・停止スイッチに触れた変更なし。

## 2. 毎日の数字（前回 wiki 01:30 版 → 今回 02:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json 02:30） | 送信 4・デプロイ 12・利益 0.179・損失 0.886 | 同じ | 0 |
| 単位（bots/） | 283（DISABLED 228） | 283（228） | 0 |
| 流し見 txs_total | 2,158 万 | 2,218 万 | +60 万 |
| 流し見 txs_24h | 1,553 万 | 1,613 万（あいかわさんの約 9.0%）・coverage 0.148・110 チェーン | +60 万 |
| u_scout_tx_earners（最新回） | 968 ブロック・131 件 | 995・204 | |
| u_earner_verify | checked 0・remaining 0 | 同じ | 入口と同じ速さで消化 |
| u_earner_follow | 214 人・7,461 行・new 10 | 203 人・6,869 行・new 12 | 人数・行が減った（古い行の整理と見込み、未確認） |
| notes/earners | 5,873 | 5,935 | +62 |
| loadavg | 8.58 / 7.82 / 7.70 | 7.77 / 7.69 / 7.65（nproc 2） | 少し良い |
| 本番 liq_flash_l2 base | watch_mc_ms p50 818・head_gap 7 | 511・5（watching 200、candidates 0） | 良くなった |
| 本番 liq_flash_l2 arbitrum | 1,367・9 | 993・7（candidates 3,747、sim_ok 0） | 良くなった |
| 本番 liq_flash_l2 optimism | 511・1 | 356・1 | |
| 中継の断り denied | live 345（累計、すべて live:base） | **live 70・research 10・paper 3（中継の再起動で数え直し）** | live の 70 件は **すべて live:base:eth_getLogs** |

歩留まり：新しい単位 0、本番の送信 0（この 1 時間）。

## 3. 分かったこと（P125）
- live-ops 02:05 の数え方が効いた。denied_by_method は `live:base:eth_getLogs` 70 件だけ。送る直前の守り（eth_simulateV1・debug_traceCall）と見張りの eth_call は 1 件も断られていない → **安全側の守りは落ちていない**。
- 断りの経路：chainstack_base は eth_getLogs に「Archive, Debug and Trace requests are not available on your current plan」（古いブロックの読み）、alchemy_base は 429、残りの base_flashblocks・pub_base_4 で空振り（denied_last の tried、waits 5）。
- 呼び出し元は live:base の liq_flash_l2（4,477）・liq_morpho_base（1,851）・morpho_hold_base（440）のどれか（中継の callers は method を分けない）。過去ブロックの eth_getLogs（借り手の掘り起こしなど）を live で読んでいる疑い。
- 中継は本番 3 bot の共有なので、無人の回では中継に手を入れない（前回と同じ判断）。

## 4. RPC での確かめ
- 新しい依頼なし（中継の数字で足りた）。

## 5. 問題の台帳
- P125 fixing（原因を eth_getLogs に絞った。次は live-ops）。P124 fixing（オーナー待ち）。

## 6. あいかわさんとの差
- いちばん差が大きいのは変わらず「本番で実際に送れた数」（送信 4・差し引き −0.707 ドル）。

## 次の一手
- **live-ops へ**：P125。live:base で eth_getLogs を投げているのがどの bot のどの読みかを確かめ（callers に method を足すか bot のログ）、過去の範囲の読みなら research レーンへ移すか、live では最新の範囲（chainstack の非アーカイブ範囲）に絞る。前後は denied_by_method の live:base:eth_getLogs の 15 分の増え（今 再起動から 70）で比べる。
- **オーナーへ（お金が要る、変わらず）**：サーバーを 4 vCPU に上げるか（loadavg 7.7／2 コア）。
- **paper-judge へ**：fb_arb_sdai_cycle_gnosis（直しの後の最初の結果、won_race の記録含む）。
- オーナーへ：ethereum の清算は max_gas_gwei 0（変わらず）。
