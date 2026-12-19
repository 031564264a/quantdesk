# 偵察 12-20 03:55：03:30 からの当たり 480 件・plausible の新しい 8 人・BSC 301〜360 行（まねる相手 0）

- 仮説：03:40 の回のあと（wiki 03:48 JST 版）に、受け取りが続く新しい相手が出ている。03:40 の依頼 21 本の答えが来ている。
- 測定（サーバーの値だけ。自分では RPC を呼んでいない）：
  - 03:40 の依頼 21 本（191 件）の答えは、wiki 03:48 版にまだ無い（**未確認・答え待ち**。次の回に読む）。
  - 流し見の当たり（03:30 JST から）：480 件・272 組・25 チェーン（notes/ledger/batch-20261220-0355-hits.md）。判定：台帳にあり 240（うち呼び出し先で 63）、小さい 20、公開の入口 5、確かめ済み 7、**深掘り候補 0**。
  - u_earner_verify：確かめたノート 4,146 → 4,157、plausible 1,565 → 1,570。plausible で台帳に無い送り主 8 人（notes/ledger/batch-20261220-0355-plausible.md）は全部**答え待ち**。証拠 16 件のうち、まだ頼んでいない 9 件（robinhood）を依頼した。
  - 調査専用の単位（research: 1）：見た単位 132 本、結果に取引なし 97 本、拾った取引 180 件（チェーン不明 2 件）。新しい取引は 2 件（ds_scout_dex_swap_ethereum）だけで、依頼した。受領書でプラスと確かめたもの 0。これは候補であって稼ぎ手ではない。
  - DefiLlama の調査：index.json は list_rows_seen 5,426 → 5,486/6,354、tvl_share_done 79.74%、候補あり 93（変わらず）。BSC 300 → 360/1,228。新しい 60 行は候補 0：adapter_unreadable 27、no_logs 23、no_candidate 4（everrise・ekubo・fynd-amm・bagels-finance）、no_contract_on_chain 2、no_address 2、legal_no_touch 2。BSC の候補 4 行（lista-dao・squadswap・landshare・valuedefi）は notes/protocols/bsc-llama-* に既にある。
- 結論：この回に仕分けたのは当たり 480 件（272 組）＋plausible 8 人＋research の単位 132 本＋BSC 60 行。**まねる相手 0、保留 0。** 次に作る上位 5 件：無し。台帳に足すべき署名：無し。
- 出した依頼 2 本・11 件（**未確認・答え待ち**）：scout-20261220-0355-plausible-robinhood（9）、scout-20261220-0355-research6-ethereum（2）。
