# 偵察のまとめ 2026-12-19 19:10 JST（scout-pc）

## 仮説
wiki が 19:01 版になり、18:40 の依頼 6 本（plausible で台帳に無い送り主の証拠の取引）の答えが届いた。その中にまねる相手がいるか、18:46 より後の当たりに新しい組があるかを見る。

## 測定（読むだけ。RPC は呼んでいない）
- 18:40 の答え 6 本（答え係 18:45 JST、research レーン）の受領書 35 件・34 組（notes/ledger/batch-20261219-1910-plausible-answers.md）：公開の入口の利用者 12、値段待ち（swap）20、未知トークンが増える 2。値段待ちの 22 組も、同じ呼び出し先を別の送り主が 1 回ずつ呼ぶ形（ethereum 0x8feab81d・0x2f68417a・0xba412d8b・0x88888888 が各 3 人、linea 0x31a239f3 が 3 人、base 0xe4a42541 は在庫の売買と確かめ済み）。
  - 手で読んだ受領書：ethereum 0x219cfd74…（ブロック 26,650,874）と 0x7e661ff3…（26,651,113）は、送り主が ETH（0.5768・0.0031）を付けて 0xba412d8b を呼び、Uniswap v4 の PoolManager 0x00000000…08a90 からトークンを受け取る＝**利用者の買い**（「未知トークンが増える」は ETH の支払いが ERC20 の差し引きに出ないため）。0x04bc917a…（26,650,572）・0x66c992b5…・0xce263c46… は Pendle の入口 0x88888888…f946 で PT と YT を同量焼いて元のトークンを受け取る＝**利用者の償還**。
  - **まねる相手 0**。
- 18:46 JST より後の当たり 685 件（426 組・24 チェーン。notes/ledger/batch-20261219-1910-hits.md）：台帳にあり 267・台帳にあり（呼び出し先）126・小さい 26・確かめ済み 7、**深掘り候補 0**。
- plausible（1,430 人。前の回 1,422）で台帳に無い 7 人（全部 ethereum。notes/ledger/batch-20261219-1910-plausible.md）：片方向の売買 1（0xb2066bfa：USDT +301,400 の受け取りだけ＝値動き持ちの売り）、答え待ち 6。答え待ちのうち呼び出し先 0xae7ab965 は Lido の stETH（関数 0xa1903eab＝submit）、0x6a000f20 は ParaSwap の入口で、利用者の見込み（受領書は**未確認**）。
- DefiLlama 調査（index.json）：chains_done_this_round 4・tvl_share_done 0.7426・protocols_with_candidates 87（変わらず）。BSC は 120 → 180/1,227 行に進んだが、この回の RPC は 1,667 回のうち 1,632 回がエラー（98%）で、121〜180 行目の no_contract_on_chain 34 行は未確認（notes/protocols/bsc-llama-20261219-1910.md、notes/problems.md の P94 を open に戻した）。
- 18:55 の依頼 4 本（ethereum・hela・robinhood・xdc の 35 件）は**答え待ち**（答え係の index.json は 18:47 JST のまま）。

## 結論
- この回に仕分けた件数：受領書 35 件（34 組）・当たり 685 件（426 組）・plausible の送り主 7 人・BSC の調査 60 行。まねる相手 0。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 出した依頼 1 本：scout-20261219-1910-plausible-ethereum（証拠の取引の受領書 17 件）。
- 前後の数字：P94 の BSC の RPC のエラーの割合 2%（18:31 の回）→ 98%（18:47 の回）。
