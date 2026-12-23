# DefiLlama の調査（2026-12-23 13:00 JST、scout-pc）

index.json（12-23 12:48 の版）：chains_done_this_round 285／376、tvl_share_done 1.0、protocols_with_candidates 171。候補の送り主 286 行は、全部すでにノートに番地がある。そこで、候補の無い行から、番地がノートに出てこない契約を値下がりの日とふだんの日で比べた（tools/scout_batch_crashaddr.py。ethereum 1,902・arbitrum 990・base 825・bsc 773・polygon 568・avalanche 531・optimism 440 の番地。**base と bsc は全区間を公開ノードが断り、読めていない**）。

| プロトコル | TVL（M、チェーンごと） | 調査の理由 | 読んだもの | 判定 |
|---|---|---|---|---|
| Aave V4（ethereum・avalanche・arc・base） | 11,374（Aave 全体）・254・138・28 | candidates・no_contract_on_chain・no_logs・no_candidate | 清算は Hub でなく Spoke が出す。Spoke を足して読んだ | **取り手あり**（earners/2026-12-23-avalanche-aave-v4-liquidation ほか 2 つ） |
| EtherFi Borrowing Market（optimism・scroll） | 538 | no_logs | 0x0078c5a4：10 時間に 17 件、取り分 1〜3.5%。Scroll は供給 0。借金の本体は Aave V4 の Spoke | 取り手あり・小さい |
| Abracadabra（arbitrum・avalanche・ethereum） | 1.3・0.02・1.6 | — | arbitrum の 0xc89958b0 が値下がりの日だけ 10 件。0x04b37639ee134a53b134aae20960682cd68da187d2f82bfeba257dee4a897e71 は +0.00185 WETH、ガス 0.00031 ETH | 取り手あり・小さい |
| Lodestar V1（arbitrum） | 0.05 | — | 借り手が自分で整理した形の 2 取引だけ | 取れない（動きが小さい） |
| Gloop・L2FINANCE（arbitrum） | 0.03・0.0004 | — | 読んだ 1 件ずつは預け入れと小さい清算（4.13 USDT） | 取れない |
| Fira（ethereum） | 36.7 | — | 値下がりの日だけ増えた印は利息の計算と引き出しで、Morpho 型の清算の印は無い | 清算 0 件（10 時間） |
| MUX・Antarctic・Derive V3・3Jane・Superfluid | 5.8・7.9・153・111・1.4 | — | 印が増えたのを見ただけ | 未確認 |
