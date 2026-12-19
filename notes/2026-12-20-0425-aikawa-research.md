# 偵察 12-20 04:25：03:40・03:55 の答え 23 本を読んだ・当たり 1,087 件・新しい plausible 4 人（まねる相手 0）

- 仮説：03:40・03:55 の依頼（plausible 8 人・research の単位）の答えに、受け取りだけの相手がいる。
- 測定（サーバーの値だけ。自分では RPC を呼んでいない）：
  - 答え 23 本（research5 の 21 本＋research6＋plausible 5 本）を tools/scout_batch_classify.py の classify_tx で仕分け：swap 108、loop_pos 67、flat 9、pay 1、error 17（not_found）。
    - plausible の証拠（base・bsc・ethereum・hyperevm・robinhood、67 件）は全部 swap か、native を払って受け取る loop_pos（value_wei > 0）＝利用者の売買。**まねない（利用者の売買）**。
    - research の loop_pos：fantom の呼び出し先 0x68248204… に 15 人以上の送り主（公開の入口の利用者、wFTM 0.0003〜0.0015）、ethereum 0x9008d19f…（CoW の決済＝solver 競争）、linea 0x2ac721a6…・0x8e595231…（WETH 0.00004〜0.0008、小さい）、polygon 0x6d122ea7…（USDC.e 2.39 を 2 回、小さい）。**深掘り候補 0**。
  - 流し見の当たり（03:55 JST から、wiki 04:16 版）：1,087 件・455 組・28 チェーン（notes/ledger/batch-20261220-0425-hits.md）。台帳にあり 241、呼び出し先で台帳にあり 171、小さい 33、確かめ済み 10。**深掘り候補 0**。
  - plausible で台帳に無い送り主 4 人（bsc 0xd037de2e・ethereum 0x6374a866・robinhood 0x2c90ee58・0x644e70a6、notes/ledger/batch-20261220-0425-plausible.md）は証拠 12 件が未依頼だったので依頼した（**未確認・答え待ち**）。robinhood 0x2c90ee58 は公開の入口の見込み。
  - 調査専用の単位（research: 1）：新しい取引 32 件（avalanche 15・fantom 4・manta 4・plasma 3・linea 2・sonic 2・ethereum 1・okb 1）を依頼した。
  - DefiLlama の調査：index.json は list_rows_seen 5,486 → 5,603/6,354、tvl_share_done 79.73%、候補あり 93（変わらず）。BSC を進行中。
- 結論：この回に仕分けたのは答えの取引 202 件＋当たり 1,087 件＋plausible 4 人＋BSC 117 行。**まねる相手 0、保留 0。** 次に作る上位 5 件：無し。台帳に足すべき署名：無し。
- 出した依頼 11 本・44 件（**未確認・答え待ち**）：scout-20261220-0425-plausible-{bsc,ethereum,robinhood}（12）、scout-20261220-0425-research7-*（32）。
