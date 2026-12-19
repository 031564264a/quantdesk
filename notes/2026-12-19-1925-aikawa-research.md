# 偵察のまとめ 2026-12-19 19:25 JST（scout-pc）

## 仮説
wiki が 19:16 版になり、18:55 の依頼 4 本（ethereum・hela・robinhood・xdc）の答えが届いた。その中にまねる相手がいるか、19:01 より後の当たりに新しい組があるか、BSC の DefiLlama 調査が進んだかを見る。

## 測定（読むだけ。RPC は呼んでいない）
- 18:55 の答え 4 本（答え係 19:03 JST）の受領書 29 件・24 組（notes/ledger/batch-20261219-1925-plausible-answers.md）：公開の入口の利用者 18、値段待ち（swap）6。値段待ちの 6 組は、関数 0x3593564c（UniversalRouter の execute）2 組・0x5ae401dc（SwapRouter02 の multicall）1 組＝利用者の売買、ethereum 0xb585ceb6 は自分あての呼び出しで USDC −4,972（自己資金の売買）、ethereum 0x2f68417a は別の送り主が 1 回ずつ呼ぶ形（前の回と同じ）、xdc 0x0b00004c は 1 回だけ。**まねる相手 0**（関数名は selector からの読みで、契約の中身は未確認）。
- 19:01 JST より後の当たり 236 件（162 組・25 チェーン。notes/ledger/batch-20261219-1925-hits.md）：台帳にあり 102・台帳にあり（呼び出し先）39・小さい 14・確かめ済み（no_profit）7、**深掘り候補 0**。
- plausible（1,435 人。前の回 1,430）で台帳に無い 6 人（notes/ledger/batch-20261219-1925-plausible.md）：片方向の売買 2（ethereum 0x1da8b0b7：USDT +269,100 の受け取りだけ、0x85f5dbd0：USDC −5,000・WETH +3.426＝値動き持ちの売買）、答え待ち 4（base 0x08fb3354 は 14:25 に「送り主 23 人が 1 回ずつ＝公開の入口の見込み」と書いた呼び出し先、ethereum 0xae7ab965 は Lido の submit の見込み。受領書は**未確認**）。
- DefiLlama 調査（index.json）：chains_done_this_round 4 → 5・tvl_share_done 0.7426 → 0.8011・protocols_with_candidates 87（変わらず）。ただし増えた 1 チェーンは BSC で、**180/1,227 行で切れたまま「済み」になっている**（last_run.txt のサーバー 19:00 JST の回：protocols_seen 180・protocols_total 0・finished true・rpc calls 2。一覧が 0 行で返った）。この 0.8011 は BSC の残り 1,047 行を見ていない数字（notes/problems.md の P95）。
- 19:10 の依頼 1 本（scout-20261219-1910-plausible-ethereum、17 件）は**答え待ち**。

## 変えたこと（前後の数字）
- tools/llama_survey.py：一覧がもう見た行数より短く返ったら済みにしない（list_shrunk）／切れたまま済みになったチェーンを続きから戻す。前：BSC protocols_seen 180・total 0・finished true。後：次の回の wiki で確かめる（目標：finished false に戻り、total 1,227 前後で 180 行目の続きから進む）。テスト 12 → 13 本。

## 結論
- この回に仕分けた件数：受領書 29 件（24 組）・当たり 236 件（162 組）・plausible の送り主 6 人。まねる相手 0。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 出した依頼 2 本：scout-20261219-1925-plausible-base（3 件）・-ethereum（10 件）。
