# 偵察のまとめ 2026-12-19 22:35 JST（scout-pc）

## 仮説
前の回（19:55）から 2 時間半あいた。答え待ちだった 19:40・19:45 の依頼 8 本の答えと、19:46 より後の当たりの中に、まねる相手（受領書で gain・loop_pos が続く送り主）がいるか。

## 測定（読むだけ。RPC は呼んでいない。wiki 22:31 版）
- **19:45 の候補の答え 7 本**（受領書 31 件・14 組。notes/ledger/batch-20261219-2235-cand-answers.md）：14 組すべて swap（増えたトークンと減ったトークンの両方）。前の回に答え待ちだった 10 組（ethereum 0x5b44e338・0x2b354ad3、unichain 0xa46b6e6b・0xdd995add・0x4edf17f0、ink 0xee685393、bsc 0x7c7a2144 ほか）は全部「両側の売買」。例：ethereum 0x2b354ad3 は 3 件で USDC −30.3・WETH +0.02082（tx 0x989c3057…）、bsc 0x7c7a2144 は 2 件で USDT +206 と別トークンの減り（tx 0xdb064381…）。→ **まねない（自己資金の売買）**。
- **19:40 の plausible の答え 1 本**（bsc 3 件・3 組。batch-20261219-2235-plausible-answers.md）：呼び出し先 0xf09bef60（関数 0xead6f976）を 3 人が 1 回ずつ、USDT +312／−55.21／−115.3 ＝公開の入口の利用者。まねない。
- **19:46 JST より後の当たり 3,727 件**（1,417 組・36 チェーン。batch-20261219-2235-hits.md）：台帳にあり 690・台帳にあり（呼び出し先）550・小さい 136・確かめ済み 28・公開の入口 11・**深掘り候補 2**（polygon 0x1458a8d2→0xcbf4cda6 5 回・流し見の純益 10.17 ドル、gnosis 0x3617cb13→0x5302d26c 46 回・10.49 ドル・マイナスの回 4）。額はサーバーの流し見の値で、受領書は**未確認**。
- **全期間の当たり 75,006 件**（11,121 組）を引き直すと、台帳に無い深掘り候補がほかに 14 組（batch-20261219-2235-candcheck.md）：base 4（0xd985b9fe 12.76 ドルほか）・ethereum 2（0xb1c3d1d8 147.57 ドル）・robinhood 4（0x3f5a585e 73.67 ドル・0xc6307994 11 回 43.97 ドル）・linea・gnosis・mantle・sonic 各 1。受領書は 14 組とも 0〜1 件で**答え待ち**。
- **plausible で台帳に無い送り主 13 人**（全チェーン。batch-20261219-2235-plausible.md）：4 人は受領書で「片方向の売買・値動き持ち」（例：ethereum 0x4b7faf61→0x1b6257ca 3 件で USDC −9,545・WETH +3.457・USDT +4,504）、1 人は公開の入口、8 人は答え待ち（ethereum）。
- DefiLlama 調査（index.json）：list_rows_seen 4,285 → 4,362/5,126、tvl_share_done 0.8384・protocols_with_candidates 88（変わらず）、今も Arbitrum。index の更新は 20:15 JST ごろが最後で、wiki 本体（22:31）より 2 時間古い。止まっているかは**未確認**（次の回に見る）。
- 答え係：pending 0・answered_total 511・最後の回 22:30 JST。

## 結論
- この回に仕分けた件数：当たり 3,727 件（1,417 組）＋受領書 34 件（17 組）＋plausible 13 人＋全期間の引き直し 11,121 組。**まねる相手 0**。次に作る上位 5 件：無し（変わらず）。台帳に足すべき署名：無し。
- 流し見の「深掘り候補」は受領書で確かめると今回も 14/14 が両側の売買。これまで受領書で確かめた候補 44 組のうち受け取り（gain・loop_pos）は 0（新しい 16 組は答え待ち）。
- 出した依頼 11 本（66 件）：scout-20261219-2235-cand-{gnosis 3・polygon 3}、-cand2-{base 6・ethereum 6・gnosis 3・linea 3・mantle 3・robinhood 12・sonic 3}、-plausible-{base 6・ethereum 18}。答えは次の回に読む。
- 気づき：tools/scout_batch_candcheck.py の表を notes/ledger に置くと、その行が次の scout_batch_hits.py で「台帳にあり」と数えられ、答え待ちの候補の依頼が出なくなる（今回は表をいったん外して依頼を書いた）。次の回に道具の側で「答え待ち」の行を台帳から除く。

## 追記 22:50 JST（道具の直し）
- 仮説：確かめ直しの表（batch-*-candcheck.md）の「答え待ち」の行が台帳に数えられ、tools/scout_batch_hits.py が候補を「台帳にあり」にして依頼を出さない。
- 直し：ledger_text が candcheck の表の「答え待ち」の行だけを読み飛ばす（ほかの表の扱いは変えない）。テスト tests/test_scout_batch_hits.py を 1 本足した。
- 測定（全期間の当たり 75,006 件・同じ wiki）：前＝表を置いたままだと深掘り候補 0 組（14 組が台帳にあり）。後＝表を置いたままで深掘り候補 15 組（表を外したときの 14 組と、この回の 2 組のうち hits の表に載っていない 1 組）。比べた指標：scout_batch_hits.py の「深掘り候補」の組数。
