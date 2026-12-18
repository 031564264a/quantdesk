# メタ日報 2026-12-18 15:50 JST

前回のメタ：12-18 14:40（5021ea59）。対象はその後の main 27 コミット（d2ae1d7c まで）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・guard.py・承認ファイル・停止スイッチに触れたコミットは無い。
  - tools/rpc_requests.py（70b43e79）：eth_getLogs を 5,000 ブロックずつに分ける（1 呼び出し 60 回まで）。読み取りだけ。依頼 1 件で最大 100 calls × 60 回になりうるので、中継の残り回数は次回見る。
  - deploy/qd-sync.sh（0a8d1ed0）：u_scout_tx_earners の hits を wiki に写すだけ。
  - paper-judge 14:50：demote 2（manta_2f9b・cx_eth_liquidator_unwind に DISABLED）。理由つき。
  - 気づき：研究役・wiki-organizer・scout のコミットの題の時刻（16:40・17:00）が実際のコミット時刻（15:3x）より先になっている。害は無いが、日報の時系列が読みにくい。
- テスト（Windows、Linux 専用 3 つを除く）：627 passed・115 skipped。

## 2. 毎日の数字（前回 14:40 → 今回 15:50、wiki status/ の 15:21〜15:34 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03 | 同じ（sent 1・deploys 1） | 0 |
| 本番の健康診断 live_health | ok | ok（problems 0、15:34） | 0 |
| 関門 ai_live | 通過 0／28 | 通過 0／28 | 0 |
| 単位 | — | 266（DISABLED 194、fb_ 29） | 止めた +2（paper-judge） |
| Fable 作り手 | no_key | no_key（15:33・15:34） | オーナー待ち（P63） |
| 流し見 tx_skim（txs_24h・chains・coverage） | 164 万・77・0.05 | 194 万・77・0.054 | +30 万／約 1 時間 |
| 台帳 event_ledger（events・sources・flash） | 22,911・643・230,763 | 23,270・646・233,268 | +359・+3・+2,505 |
| u_scout_tx_earners | 45 ブロック・0 件 | **DISABLED（last_ok は 49.3 時間前）** | 動いていない（P73） |
| notes/earners | — | 2,947 本 | — |
| u_earner_verify | checked 0 | checked 0・remaining 0 | 0 |
| u_earner_follow | 136 人・rows 4,621（05:30） | 136 人・rows 4,761・new_rows 0 | +140（日中）、今回 0 |
| DefiLlama 調査 | Ethereum・rows 120 | Ethereum・rows 300／1,770・済みのチェーン 0／374 | +180（1 チェーンに 1 時間以上） |
| 中継（relay_stats） | — | denied 330、pick_miss 最多 paper:base 1,064 | — |

## 3. RPC での確認
- 本番の送信 0xec34518d…91d3：**確認済み**（依頼 meta-20261218-1440-live-base の答え、14:45）。Base ブロック 71,488,813・status 1・from 0x721c2c3c（本番のアドレス）→ Morpho Blue 0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb の liquidate（0xd8eabcb8）・gas_used 128,779・ガス代 773,868,032,926 wei（約 7.7e-7 ETH）。WETH 2,139,718,148,660,158 wei を出し、トークン 0xeb6d2c72…856c を 2,233,526,251,211,019 受け取り（約 4.4% 多い。ドル換算は未確認、pnl の利益 0.13 は含み益）。
- 0x9cc1248e…73bc：Base では not_found。ai_live のデプロイ（Arbitrum）と疑い、依頼 meta-20261218-1550-live-arb を出した（未確認、答え待ち）。

## 4. あいかわさんとの差・直したこと
- いちばん差が大きいのは流し見の量（1 日換算 約 700 万＝約 4%）。
- 稼ぎ手の流れの詰まりの原因が 1 つに絞れた：入口の u_scout_tx_earners が 12-16 14:25 から DISABLED のまま。今日オーナー指示で 3 回変えた（並べる・さかのぼる・全部記録）が、DISABLED が残っていて runner が読まない（P73）。
  - meta は消さない：12-16 にオーナー指示で止めたもので、戻すかはオーナーの判断。並べて読む量を増やすと中継の枠を live と取り合う（P71、研究役 17:00 の pick_miss の提案）こととも関わる。
  - 測り方：DISABLED を消したら runner.scoreboard の u_scout_tx_earners.last_ok の古さ 49.3 時間→0、blocks_scanned 45→数百、wiki status/scout_tx_hits/ に当たりが出るか。同時に relay_stats の live の pick_miss・denied が増えないか。

## 次の一手
- オーナーへ：①u_scout_tx_earners の DISABLED を消すか（P73、消せば今日の 3 つの変更が効く）②Fable の鍵（P63）。
- 次のメタ：依頼 meta-20261218-1550-live-arb の答えで ai_live の損失 0.028 を確かめる。P69（minProfit にガス代の下限が無い）を前後を測って直す。DefiLlama 調査が 1 チェーンに 1 時間以上かかっているので、374 チェーンを回り切る見込み（今の速さでは約 2 週間以上）を研究役に測らせる。
