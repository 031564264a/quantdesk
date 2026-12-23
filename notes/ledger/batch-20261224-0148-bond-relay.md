# 名前がノートに一度も出ていなかった仕組み 2 つ（2026-12-24 01:48 JST、scout-pc）

探し方：仕組みの名前 約 480 個を notes・bots・agents・tools の全文と突き合わせ、0 件のものから、呼んだ人に報酬が出る・時間で値段が変わるものを公開 RPC（tools/rpc_quick.py）で読んだ。

| チェーン | 契約 | 仕組み | 測った数字 | 判定 |
|---|---|---|---|---|
| ethereum | Bond Protocol の窓口（Aggregator 0x007a66a2a13415db3613c1a4dd1c942a285902d1、FixedTerm の Teller 0x007f7735baf391e207e3aa380bb53c4bd9a5fed6） | Olympus の利回りの買い戻し（持ち主 0x271e35a8555a62f6ba76508e85dfd76d580b0692）が、USDS で OHM を買う市場を 1 日 1 つ開く。待ち時間 0 で、買い取りの値段は時間で上がる | 1,023 市場のうち生きているのは 1 つ（1022 番）。直近 22,000 ブロック（約 3 日）で 21 件・計 約 6,780 USDS。21 件中 17 件は 1 つの契約 0x0c258a01（送り主は 8 者）。手元に残った WETH は小さい輪で 1 件 0.00006〜0.00056、ガス 0.000033〜0.000224 ETH、差し引き 0.00002〜0.00035 ETH | まねない：1 日 7 件・全員で 約 0.0003 ETH。値段が上がっていく途中の損益の境目で取られる（cap・Sky と同じ形）。0.866・0.036・0.016 WETH に見える 3 件は native の足を引いていないので利益と読まない（未確認） |
| arbitrum・optimism | 同じ番地の Bond Protocol | 同上 | 市場 151・6 のうち生きているもの 0 | 終わっている |
| base | Aerodrome の Relay（AutoCompounder 60 本。factory 0x825223f246c98a0ba2b05a90701c9db5810831f2・0xd36dab3bef6dd077bc4d59098d03ff1053e17397） | `rewardAndCompound()` はだれでも呼べて、溜まった AERO の 1%（factory の rewardAmount() で 1 本 10 AERO まで）が呼んだ人に出る | いちばん大きい veAERO Maxi（0xc9814f18、905 万 AERO）は 10-14 から投票していない。鎖の上の AERO の残高は全部 0。投票した先（2,013 プール）のもらい忘れも上位 20 本で 0。12-17 の週に中の量が増えた Relay は 0 本（引き出しだけ） | まねない：仕事そのものが止まっている |
| optimism | Velodrome の Relay（AutoCompounder 35 本） | 同上（1 本 10 VELO まで） | 上位 25 本のもらい忘れは 9 行・合計 1 ドル未満（いちばん大きいのは 0.22 USDC）。846 プールのうち 285 は読めていない（新しいプール） | まねない |

証拠の取引（Bond）：0xbe4b72079745625eb9ca8b49ac0e93cd6b54cc2a495850dd8e12d73454507e0f・0x5895881d370b5c292f3a32cdeb2e266a570755f724da0e24085f19133ee7d9f3・0x1148a56e01c0ca103932cd56489cbbb2d25333b052d6afb8f084102910379b5e
確かめた呼び出し：isLive(uint256)・getMarketInfoForPurchase(uint256)・Bonded(uint256,address,uint256,uint256) のログ・escrowType(uint256)（Base 132,792 番・Optimism 34,493 番まで全部）・locked(uint256) を 24 時点・lastVoted(uint256)・earned(address,uint256)。Base のブロック 74268058、Optimism の 161222666、Ethereum の 26694317。
