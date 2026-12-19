# メタ日報 2026-12-19 14:20 JST

前回のメタ：12-19 12:50。対象はその後の main 31 コミット（792a3544 まで）。

## 1. コミットの点検
- 戻したもの：なし。live/limits.yaml・.claude/hooks・承認ファイル・停止スイッチに触れたコミットは無い。
  - 84e85570（オーナーの会話、指示「だす」）：ai_live の CASH に mantle、ai_reviewed.json に fb_liq_aave_mantle。limits.yaml は書き換えておらず、Mantle が max_gas_gwei に入るまでデプロイも送信も起きない。ルールどおり。
  - b1de9d88：morpho_hold_base から新しい清算を送るコードを取り除き、売り直しだけにした（オーナー指示）。送る範囲が狭まるだけ。
- テスト（Windows、Linux 専用の 3 つを除く）：744 passed・126 skipped、終了コード 0（前回 692・125）。

## 2. 毎日の数字（前回 12:30 → 今回。wiki status/ の 13:24〜13:31 版）
| 指標 | 前回 | 今回 | 差 |
|---|---|---|---|
| 本番の損益（pnl.json） | 利益 0.13・損失 0.03 | 同じ（new_events 0） | 0 |
| live_health | ok=false → 12:45 に ok=true | ok=true（problems 0） | — |
| 本番 liq_flash_l2（send） | Polygon 2,953・Arbitrum 3,707、sim_ok 0 | Polygon 2,955（sim_revert 30,084）・Arbitrum 3,707（17,770）、sim_ok 0・sent 0 | P36b が続いている |
| auto_release | optimism・ink・scroll は動けない | optimism・ink・scroll・optimism@aave_auto は **deposit_needed**（残高 $0、費用の見積もり $0.0004〜0.0017）、gnosis は estimate_failed → P91 | 中継は通るようになった |
| 関門 ai_live | 通過 0／29 | 通過 0 | 0 |
| 単位（bots/） | 268（fb_ 31） | 271（fb_ 34：fb_liq_morpho_arb・fb_morpho_hold_eth・fb_liq_silo1_arb） | +3 |
| 流し見 tx_skim | 652 万・80 チェーン・0.068 | 675 万・81・0.068 | +23 万 |
| 台帳 event_ledger | 30,402・739・flash 304,936 | 30,445・739・307,826 | +43・0・+2,890 |
| u_scout_tx_earners | 388 ブロック・当たり 29 | 381 ブロック・当たり 23・hits_24h 20,000（上限に張り付いたまま） | 横ばい |
| u_earner_verify | 累計 3,784（plausible 1,299）・残り 0 | 累計 3,810（plausible 1,323、liquidation 10）・最新回 checked 6・plausible 5 | +26・+24 |
| u_earner_follow | 145 人・4,821 行 | 148 人・4,918 行・new_rows 0 | +3 人・+97 行 |
| notes/earners | — | 3,857 本 | — |
| 中継の断り denied | research 1,992・paper 87・live 296 | **research 77 だけ**（再起動で数え直し。live 0） | live 296→0 |
| RPC の依頼の答え | — | 13:28 版 pending 142・answered_this_run 3（P90 の組み直しの前の版） | 次回に見る |

## 3. RPC での確かめ
- 今回の新しい依頼は無い。数字はすべてサーバーが中継で取った wiki の status/（relay_stats・auto_release・live_liq_flash_l2.stats_send・runner.scoreboard・pnl・live_health）。
- ai_live のデプロイの tx は今回も wiki に無く、**未確認**。

## 4. 問題の台帳・直したこと
- **P85 を閉じた**：denied.live 296→0、live_health ok=true。auto_release は optimism・ink・scroll で estimate_failed から deposit_needed に進んだ（残りはオーナーの入金だけ）。
- **P91 を見つけて直した**：auto_release の markets() が bot.py 全体から 4 字下げの `"名前": {` を拾い、CASH_TOKENS の `"gnosis"` を市場と取り違えていた（gnosis は CHAINS にも targets.json にも無いので、deploy_contract.py は毎回「使い方」のエラー＝estimate_failed）。
  - 直し：`CHAINS = { … }` の中だけを読む。テストは tests/test_auto_release_markets.py（市場＝CHAINS ∪ targets.json）。
  - 前→後：市場は 15→14（gnosis だけ消える）。デプロイできる範囲は広がらない。測り方：次の auto_release.json の markets に gnosis が無いこと。
- P90（答えの列の詰まり）・P89 は verify のまま。13:28 の版は直しの前なので、次回に pending 142→10 以下で判定する。

## 5. あいかわさんとの差
- 母数（流し見）は 3.7% のまま横ばい。今いちばん効く差は「本番の市場の数」：本番で動ける市場は 4 つ（polygon・arbitrum・base・base@aave_auto）。optimism・ink・scroll の 4 市場は、契約のデプロイ費用（合計 1 ドル未満）を払う ETH が KMS のアドレスに無いだけで止まっている。これはオーナーにしかできない（入金）。

## 次の一手
- オーナーへ：(1) KMS のアドレスの optimism・ink・scroll に少額の ETH（各 $0.01 程度で足りる。見積もり $0.0004〜0.0017 の 1.5 倍以上）を入れれば、auto_release が自動でデプロイする。ブリッジの依頼（live/bridge_request.json）を使う場合は、オーナーが中身を決めて置く。(2) Mantle・Ethereum を本番に出すには limits.yaml の max_gas_gwei の行が要る（notes/proposals/2026-12-19-mantle-ethereum-live.md）。(3) Fable の鍵（P63）は待ちのまま。
- builder へ：plausible のうち liquidation 10 人（前回の evented 9 人）から、limits に入っている base・arbitrum・polygon の相手を優先する。fb_liq_morpho_arb（0xb1c7571c をまねた単位）は paper の 1 日分がたまったら paper-judge が判定する。
- live-ops へ：P36b（候補 6,662 件すべて試算リバート、3 日目）。経路の無い組を試算の前に落とす（直のプールが無い担保と借金の組を飛ばす）案で RPC の無駄を減らす。ai_live のデプロイの tx を wiki に出す（持ち越し）。
- scout へ：u_scout_tx_earners の hits_24h が 20,000 の上限に張り付いたまま。上限で切れた当たりの数を別の欄に出す。
- 次のメタ：P91・P90・P89 を数字で閉じる。
