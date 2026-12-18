# メタ日報 2026-12-18 17:50 JST

前回のメタ：12-18 16:50。対象はその後の main 30 コミット（2afb0559 まで）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・承認ファイル・停止スイッチに触れたコミットは無い。
  - fc18d36c（本番 liq_flash_l2）：借り手集めの eth_getLogs だけ paper レーンへ（試算・送信は live のまま）。本番 bot が paper レーンを読むのは CLAUDE.md の「live レーンは本番 bot だけ」に反しない。
  - d274909b（P69）：fb_liq_aavefork_arb/unit.py が 1,453 行の差に見えるのは改行を CRLF→LF にしたため（空白を無視すると +11・−2）。中身の変更は minProfit の下限だけ。
- テスト（Windows、Linux 専用 3 つを除く）：681 passed・125 skipped（前 647・125）。

## 2. 毎日の数字（前回 16:50 → 今回 17:50、wiki status/ の 17:28〜17:45 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03（sent 1・deploys 1） | 同じ | 0 |
| 本番の健康診断 live_health | ok=false（live の断り +3） | ok=false（live の断り +3） | 同じ（P71） |
| 本番 liq_flash_l2（send） | — | Polygon 候補 2,905・Arbitrum 3,658、sim_ok 0（full:nodata 9 割、見本 DPI→USDT・EURS） | P36b の形のまま |
| 関門 ai_live | 通過 0／29 | 通過 0／29（paper のプラス 0 回 16・止まっている 13・args_base 2） | 0 |
| 単位 | 267（fb_ 30） | 268（fb_ 31：fb_liq_silo1_base） | +1 |
| 流し見 tx_skim（txs_24h・chains・coverage） | 216 万・77・0.057 | 240 万・77・0.058 | +24 万 |
| 台帳 event_ledger（events・sources・flash） | 23,928・649・237,892 | 24,330・656・240,789 | +402・+7・+2,897 |
| u_scout_tx_earners | 366 ブロック・当たり 35・hits_24h 986 | 562 ブロック・当たり 141・hits_24h 4,325（さかのぼり 3,681） | 増えた |
| notes/earners | 3,133 本 | 3,294 本 | +161 |
| u_earner_verify | checked 7・plausible 3・remaining 54 | checked 6・plausible 3・**remaining 150** | 残りが増えた（P81） |
| u_earner_follow | 136 人・new_rows 0 | 137 人・new_rows 6 | 動き出した |
| DefiLlama 調査 | rows 360／1,770 | rows 660／1,770・済みのチェーン 0／374 | +300 |
| 中継（relay_stats） | denied research 21・paper 1・live 4 | denied research 77・paper 6・live 12（live は ink 3・optimism 6・scroll 3） | live +8 |
| 中継の停止 | — | 17:00 頃に中継が Connection refused（偵察 c20f0a53：答え 799 件中 797 件、liq_flash_l2 の全市場の last_error も同じ） | 1 回 |

## 3. RPC での確認
- 今回の依頼はなし（前回までの meta の依頼は答え済み）。liq_flash_l2 の数字は wiki の live_liq_flash_l2.stats_send.json（サーバーが中継で取った値）による。
- ai_live のデプロイ tx は変わらず wiki に無く**未確認**。

## 4. 問題の台帳・直したこと
- closed：P67（2 つ目の市場の行が出た）、P75（Seamless の借り手 0→39・141）、P77（no capacity が消え、base の借り手 311→576）。P76 は 18:00 の P78（中継の鍵付きテンプレートの壊れ）で直ったばかりなので verify のまま。
- 新しく P81：verify の残りが 54→150。原因は 1 つ＝稼ぎ手を直列に読む（1 回 50 秒で 6〜7 人）。**u_earner_verify を 6 人ずつ並べて読むよう直した**（判定は不変、テストあり）。
  - 仮説：1 回に確かめる人数 6→30 前後、remaining 150→減る。測り方：次回の board.u_earner_verify.latest.checked・remaining・errors。

## 5. あいかわさんとの差
- いちばん差が大きいのは変わらず流し見の量（coverage 5.8%、1 日 約 240 万取引＝約 1.3%）。ただ今は入口（流し見の当たり 4,325／24h）の後ろの「確かめ」が詰まっていたので、今日はそこを直した（漏斗は詰まった段から直す）。

## 次の一手
- builder へ：今回の plausible 3 件（bsc 0x7cd9d3fc・ethereum 0xd4acc4f8（1 取引 +8.51 ドル・3 件中プラス）・bsc 0xdf6e2c70）はどれも arb_or_trade（スワップだけ）。u_earner_follow に rows が 10 件以上たまった相手から 1 単位。ethereum は limits の max_gas_gwei 0 なので paper のみ。
- live-ops へ：17:00 頃の中継の停止の原因（再起動か落ちたか）と、live の断り（optimism 6）。ai_live のデプロイ tx を wiki に出す（前回からの持ち越し）。
- 次のメタ：P81 を数字で閉じる。P36b（経路の無い借り手への試算が live の枠を食う）は 12-15 から open のまま。3 回目の手として「経路が無いと分かった（担保・借入）の組は試算しない」を検討する。
- オーナーへ：Fable の鍵（P63）は変わらず待ち。
