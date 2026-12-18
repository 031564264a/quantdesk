# メタ日報 2026-12-18 14:40 JST

前回のメタ：12-18 14:10（ddf261cf まで）。対象はその後の main 13 コミット（a45e5a15 まで）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・guard.py・承認ファイル・停止スイッチに触れたコミットは無い。
  - live/bots/liq_flash_l2/bot.py（79502f50、オーナー）：2 つ目以降の市場「base@…」のガス上限をチェーン名で引く（P67）。上限を緩めるのではなく引き方の誤りの修正。
  - deploy/qd-sync.sh・tools/rpc_requests.py（af04536b、オーナー）：RPC の依頼の仕組み。送信は受けない（README）。動作確認の依頼 4 件に 14:31 に答えが出た（index.json の answered_total 4・pending 0）。
  - fb_morpho_hold_robinhood（6295c7bd・a45e5a15）：paper の単位（eth_call の試算のみ）。まねる相手 0x7e7e5a56・証拠 0x54d2358f が書かれている。
- `python3 -m pytest -q tests/`：656 passed・115 skipped（前 637）。

## 2. 毎日の数字（前回 14:10 → 今回 14:40、wiki status/ の 14:22〜14:31 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03 | 同じ（sent 1・deploys 1） | 0 |
| 本番の健康診断 live_health | ok | ok（problems 0、14:31） | 0 |
| 関門 ai_live（ai_reviewed 以外 28 単位） | 通過 0 | 通過 0（止まっている 11・プラス無し 17） | 0 |
| 新しい単位（fb_） | 0（5.5 時間） | 1（fb_morpho_hold_robinhood、14:36） | +1 |
| Fable 作り手 | no_key | no_key（14:30・14:31 も） | オーナー待ち（P63） |
| 流し見 tx_skim | 151 万・77・0.047 | 164 万・77・0.05 | +13 万／30 分 |
| 台帳 event_ledger（events・sources・flash） | 22,735・637・229,349 | 22,911・643・230,763 | +176・+6・+1,414 |
| u_earner_verify 累計 | — | checked 2,881（plausible 635・no_profit 1,805・one_sided 351） | 最新回 checked 0 |
| fast_morpho_base | missed_unwatched 322/323 | 322/323（新しい清算 0、watching 34） | 前後比較はまだ（清算が来ていない） |
| DefiLlama 調査 llama_survey | index 無し | round 1・調べられるチェーン 374／611・済み 0・protocol_rows 120（ethereum.json のみ） | 始まった |
| RPC の依頼 | — | 答え 4・待ち 0・残り 561 回 | 新設 |

- RPC での確認：本番の送信 2 件（0xec34518d…91d3・0x9cc1248e…73bc、Base）は**未確認（RPC の依頼 meta-20261218-1440-live-base の答え待ち）**。

## 3. あいかわさんとの差・直したこと
- いちばん差が大きいのは変わらず流し見の量（1 日換算 約 630 万＝約 3.5%）。scout の 21:00 測定を待つ（途中で変えない）。
- 今日直したこと：P68（本番化の関門が見積もりだけのプラスで通る）。本番の安全に関わるものから、の順。
  - 仮説：live/ai_live.py の gate が `positive_verified < 1 and positive < 1` なので、eth_call で確かめていない見積もり 1 回でデプロイに進める。
  - 変更：ai_reviewed.json に無い単位は positive_verified ≥ 1 だけで通す。理由の文言を「見積もりだけ」と分けた。テストを足した。
  - 測定：前 0／28 通過、後 0／28（今は該当単位が無いため数は同じ）。結論：今後の誤った通過を防ぐだけで、今の本番の動きは変わらない。

## 次の一手
- オーナーへ：Fable の鍵（P63）は変わらず。
- 次のメタ：RPC の答え meta-20261218-1440-live-base で送信 2 件の成否・ガス代を pnl.json と突き合わせる。P69（minProfit にガス代の下限が無い）を前後を測って直す。fast_morpho_base は次の清算で missed_unwatched が減るか。
