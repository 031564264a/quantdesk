# DefiLlama の調査：アダプタが読めない（adapter_unreadable）貸し借りを、清算の印から逆に見た 4 件（2026-12-23 06:42 JST、scout-pc）

調査の表で adapter_unreadable は 3,934 行、no_logs は 3,557 行。貸し借り・てこ・CDP のうち、番地が 1 つも取れず、名前がノートに無い行は 1,622（EVM でないチェーンを含む）。この中に取り手のいるものがあった。

| チェーン | プロトコル | 誰が・何をして・何を受け取るか（公開 RPC） | 判定 |
|---|---|---|---|
| flr | Enosys Loans | 15 者が割れた Trove を清算し、担保の 0.5% ＋ 0.1 WFLR。148 日で 112 件・約 9,170 ドル、ガス 約 65 ドル（earners/2026-12-23-flare-enosys-trove-liquidation） | **取り手あり**（稼ぎ手が fb_keeper_enosys_flr を作った） |
| pls | LiquidLoans | 5 者が割れた Vault を清算し、1 個 200 USDL ＋ 担保の 0.5%。180 日で 10 件・ガスの後 約 7,123 ドル（earners/2026-12-23-pulsechain-liquidloans-liquidation） | **取り手あり**（作る候補） |
| rsk | Sovryn Zero | ZUSD 0xdb107fa69e33f05180a4c2ce9c2e7cb481645c2d のどの読み取りも「Zero: emergency shutdown」で取り消し。60 日ほど前は動いていて（発行 約 190 万 ZUSD）、30 日ほど前には止まっていた | 取れない（止まっている） |
| ethereum | Silo v1 | 68 個の市場を読んだ。焦げ付きでない借金は USDC の市場の 3,132 XAI と小口だけ（ledger/ethereum-0x2eaf84b4） | 取れない（中身がほぼ無い） |

候補の無いものの理由は変わらず、no_logs＝読んだ範囲が短い（2,000 ブロック）か工場の番地、adapter_unreadable＝番地をコードから取り出せない、no_contract_on_chain＝その番地に契約が無い。

次：1,622 行のうち EVM の上位（HyperLend Pooled、RealT RMM、Felix CDP、SparkDEX Perps、Vena Finance、HypurrFi Pooled、Kashi）。Felix は稼ぎ手が 06:08 に測っている。
