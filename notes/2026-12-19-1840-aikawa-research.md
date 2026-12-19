# 偵察のまとめ 2026-12-19 18:40 JST（scout-pc）

## 仮説
wiki が 18:31 版になり、18:10 の依頼の答え 3 本（base・bsc・ethereum）が届いた。plausible で台帳に無い送り主と、BSC の調査の次の 60 行に、まねる相手がいるかを見る。

## 測定（読むだけ。RPC は呼んでいない）
- 届いた答え：scout-20261219-1810-plausible-base（受領書 4 件）・-bsc（11 件と not_found 1 件）・-ethereum（13 件）。答え係の時刻は 18:15 JST。18:15 の依頼 23 本と 18:30 の 1 本は答え待ち。
- plausible で台帳に無い送り主を引き直した（tools/scout_batch_plausible.py）：
  - base・bsc・ethereum の 19 人（notes/ledger/batch-20261219-1840-plausible.md）：深掘り候補 4・片方向の売買 4・公開の入口 3・答え待ち 8。
  - ほか 16 チェーンの 73 人（notes/ledger/batch-20261219-1840-plausible-others.md）：片方向の売買 35・公開の入口 21・答え待ち 9・深掘り候補 7・保留 1。
- 答え待ち 8 人を呼び出し先で引き直した（tools/scout_batch_target.py、notes/ledger/batch-20261219-1840-target.md）：利用者の売買 3（bsc 0x10ed43c7 は受領書 75 件、ethereum 0x88888888 は 31 件、0x8feab81d は 60 件）・在庫の売買 1（base 0xe4a42541、8 件）・保留 2・受領書なし 2。
- 深掘り候補 4（bsc、呼び出し先 0x57b70edd8c70a655855c0bf92ff9b195394e1860・関数 0x07aba09d）を受領書で読んだ：届いている受領書は 12 件・送り主 12 人が 1 回ずつ（ブロック 139,373,381〜139,432,024）。送り主の受け取りは USDT 8.41〜42.4（8.49 が 6 人、その 2 倍・4 倍・5 倍の額が並ぶ）とトークン 0x5c401134 1.09〜5.55。例 0x946c1f65f97fe66ca015eab48d0a464d0e98720deac47828293857c0b2b0f147（ブロック 139,396,035・ガス 1,792,984）では 0xabe0e167 が USDT 17.43 を払い、送り主 8.36 のほか 11 のアドレスに 0.12〜4.69 が配られる。＝利用者が自分の分を受け取る公開の入口（配り先が多段）で、**まねない**。notes/earners の 26 人がこの呼び出し先。
- ほかのチェーンの深掘り候補 7（ink 2・sonic 5）：安定コイン・WETH の増えが受領書に無い。ink の 2 人は増えたトークンが呼び出し先自身（持ち分の発行の見込み、**未確認**）。sonic の 5 人は主張の合計が 0.002〜15.2 ドルで小さい（0xba122222 は Balancer の Vault＝公開の入口）。＝まねる相手なし。
- 18:16 JST より後の当たり 679 件（438 組・22 チェーン。notes/ledger/batch-20261219-1840-hits.md）：台帳にあり 255・台帳にあり（呼び出し先）151・小さい 20・公開の入口 5・確かめ済み 7、**深掘り候補 0**。
- DefiLlama 調査の BSC の 61〜120 行目（notes/protocols/bsc-llama-20261219-1840.md）：候補 3 件（SquadSwap Thanos＝薄い裁定、Landshare・ValueDefi＝利用者の引き出し）で、まねる相手 0。BSC の RPC のエラーは 93% → 2%（746 回のうち 16 回）。
- 調査の進み（index.json）：chains_done_this_round 4・tvl_share_done 0.7424・protocols_with_candidates 87（前 84）。BSC は 120/1,227 行。

## 結論
- この回に仕分けた件数：当たり 679 件・plausible の送り主 92 人・BSC の調査 60 行。まねる相手 0。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 出した依頼 6 本（証拠の取引の受領書 36 件）：scout-20261219-1840-plausible-base 3・-bsc 4・-ethereum 14・-hyperevm 10・-linea 4・-monad 1。
- 気づき：tools/scout_batch_plausible.py は、表を notes/ledger に書いたあとに --request を付けて走らせると対象が 0 になる（表の本文で台帳入りと見なすため）。この回は表を退避して依頼を作った。--out と --request は同じ 1 回で付けること。
