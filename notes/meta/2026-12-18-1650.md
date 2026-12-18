# メタ日報 2026-12-18 16:50 JST

前回のメタ：12-18 15:50（0ea4ec35）。対象はその後の main 33 コミット（b4d58152 まで）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・承認ファイル・停止スイッチに触れたコミットは無い。
  - live/ai_live.py（5ece9714、オーナー指示 16:55）：送る直前に eth_simulateV1（無ければ debug_traceCall）で自分に残るトークンを数え、CASH 以外が増える・純益がガス代以下・確かめられないときは送らない。読んだ限り、例外はすべて「送らない」側に倒れている。
  - live/bots/morpho_hold_base（21fb6623、オーナー指示 17:30）：NEW_POSITIONS=False で新しい清算を送らない。売れ残りの売り直しだけ続ける。
  - deploy/qd-sync.sh（c64bb4c5）：RPC の答え係を別ユニット qd-rpc-requests（840 秒まで）に。中継の枠を live と取り合う恐れは P71 で見る。
  - b94d98d6：u_scout_tx_earners の DISABLED を消した（オーナー判断 16:45）。
- テスト（Windows、Linux 専用 3 つを除く）：647 passed・125 skipped（前 627・115）。

## 2. 毎日の数字（前回 15:50 → 今回 16:50、wiki status/ の 16:21〜16:30 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03 | 同じ（sent 1・deploys 1、new_events 0） | 0 |
| 本番の健康診断 live_health | ok | **ok=false**（relay の live の断りが 3 回増えた：ink 1・optimism 2・scroll 1） | 問題 +1 |
| 関門 ai_live | 通過 0／28 | 通過 0／29（paper のプラス 0 回 14・単位が止まっている 13・args_base 不正 2） | 0 |
| 単位 | 266（DISABLED 194、fb_ 29） | 267（DISABLED 194、fb_ 30） | 作った +1（fb_liq_euler_hyperevm_f9bb） |
| 流し見 tx_skim（txs_24h・chains・coverage） | 194 万・77・0.054 | 216 万・77・0.057 | +22 万 |
| 台帳 event_ledger（events・sources・flash） | 23,270・646・233,268 | 23,928・649・237,892 | +658・+3・+4,624 |
| u_scout_tx_earners | DISABLED・49.3 時間止まり | **動いている**：53 チェーン・366 ブロック・当たり 35・hits_24h 986 | 再開（P73 closed） |
| notes/earners | 2,947 本 | 3,133 本 | +186（earn/harvest 2 回） |
| u_earner_verify | checked 0・remaining 0 | checked 7・plausible 3・remaining 54（主張 5.49 → 確かめ −7.31 ドル） | 流れが戻った |
| u_earner_follow | 136 人・rows 4,761・new_rows 0 | 136 人・rows 4,762・new_rows 0 | +1（詰まり） |
| DefiLlama 調査 | Ethereum・rows 300／1,770 | Ethereum・rows 360／1,770・済みのチェーン 0／374 | +60／時（1 チェーンに約 30 時間の速さ） |
| 中継（relay_stats） | denied 330 | denied（今の窓）research 21・paper 1・live 4。pick_miss 最多 research:anubi 221・unichain 114 | 鍵付きの無料枠を広げた後 |

## 3. RPC での確認
- 依頼 meta-20261218-1550-live-arb の答え（16:01）：Arbitrum でも 0x9cc1248e は not_found。wiki を探すと、**0x9cc1248e…73bc は取引ではなく Morpho の市場の id**（status/fast_morpho_base.tail.jsonl の "market"）だった。14:40・15:50 の meta の読み違い。依頼はもう出さない。
- ai_live の損失 0.028 ドル（deploys 1）のデプロイの取引は wiki の status/ に載っていない（ai_live.json に tx が無い）ので**未確認**。live-ops へ：ai_live のデプロイ・送信の tx を status/ai_live.json（または pnl.json の events）に書き出す。

## 4. あいかわさんとの差・直したこと
- 直したこと：P73 を数字で閉じた（last_ok の古さ 49.3 時間→3 分、blocks_scanned 45→366、hits_24h 0→986、verify の remaining 0→54）。objective.md の「今」の列を更新。前回までの 0x9cc1248e の読み違いを直した。
- いちばん差が大きいのは、変わらず流し見の量（coverage 5.7%）。ただ入口が動き出したので、今の詰まりは次の段の **u_earner_follow の new_rows 0**（136 人のまま、新しい plausible の稼ぎ手を拾っていない）。
  - 測り方：次回、follow の earners_followed 136→増えるか、new_rows 0→プラスか。増えなければ次のメタが u_earner_follow の稼ぎ手の読み込み（どの判定・どのノートを対象にするか）を読んで原因を 1 つに絞る。

## 次の一手
- builder へ：u_earner_verify の今回の plausible 3 件（wiki runner.scoreboard の board.u_earner_verify.latest.earners）のうち dataset（u_earner_follow の rows）のある相手から 1 単位。無ければ follow に載るのを待つ。
- live-ops へ：live_health の live_denied（3 回）。研究役 17:00 の提案（live 専用の枠、P71）とあわせて、ink・optimism・scroll の live の提供元を確かめる。ai_live のデプロイ tx を wiki に出す。
- オーナーへ：Fable の鍵（P63）は変わらず待ち。
