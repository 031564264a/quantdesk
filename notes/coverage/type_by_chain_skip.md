# 型 × チェーンの表で「作らない」と決めた行・突き合わせの誤り（1 行ずつ。日付・行・理由・数字）

| 日付 | 型 | プロトコル@チェーン | 理由 |
|---|---|---|---|
| 12-24 | Aave v3 型の清算 | Aave V3 ＠ Ethereum（突き合わせの誤り） | 表は fb_liq_aave2_eth（Aave v2）・fb_liq_aave4_*（Aave V4）が当たって「単位あり」だったが、v3 の Pool 0x87870bca を見る単位は 0 本だった。12-24 19:04 に fb_liq_aave3_main_eth を作った（12-05 に 16.7 時間で清算 3,793 件。fb/2026-12-24-1905-aave3-main-eth-facts） |
| 12-24 | Aave v3 型の清算 | Seamless V2 ＠ Ethereum（未確認のまま） | 番地を確かめていない（Seamless は Base の名前で、Ethereum の 4,108 万ドルが何の契約かをまだ読んでいない）。次の回に DefiLlama の調査（status/llama_survey）の番地から読む。作らないと決めたわけではない |
| 12-24 | Euler v2 の清算 | Euler V2 ＠ Sonic | 作らない（凍った市場）。12-24 19:29 に工場 0xf075cc86…4cfb（getProxyListLength 174）から全金庫を公開 RPC で読んだ。借金のある金庫 14。scUSD 1,540 万・wS 430 万枚・USDC.e 368 万・USDC 75 万＋72 万・stS 15.7 万枚は、どれも現金 0・年利が上限（69.31%／138.63%）に張り付き＝返されない借金に利息が積もっているだけ。現金のある動いている金庫は wS 3.15 万枚（年利 4.99%）・USDC.e 1,025・RZR 1,880 枚の 3 つで、合計 数千ドル。読むのに使ったのは totalBorrows・cash・interestRate だけで、担保の値段と借り手は読んでいない |
| 12-24 | Euler v2 の清算 | Euler V2 ＠ Avalanche・Binance・Plasma・Linea・Berachain | 作らない。調査役が 12-24 17:23〜17:30 に工場から読んだ（notes/ledger/batch-20261224-1723-euler-chains-state.md）：Avalanche は約 4,200 万ドルが担保割れか年利 0〜0.2% の凍った市場、Binance は 1,315 万ドルが年利の止まった凍った市場で動いているのは約 18 万ドル、Plasma は 97% が値段固定・年利 0、Linea は mUSD 11,779 ほか、Berachain は合計 約 27 万ドル |
| 12-24 | Euler v2 の清算 | Euler V2 ＠ Unichain | 保留。借金は WETH 270.5・ドル 約 2.7 万。40 日ぶんで読めた清算 7 件・実のあるもの 1 件（残り 約 6.5 ドル。notes/earners/2026-12-24-unichain-euler-liquidation.md） |
| 12-24 | Dolomite の清算 | Dolomite ＠ Ethereum | 作らない。Opus の稼ぎ手が 12-24 に読んだ（notes/ledger/ethereum-dolomite-0x003ca23f.md）：12-05 の清算 18 件のうち大口 9 件は許可制（別の番地で流すと 7 件が「Invalid partial liquidator」）、誰でも取れた 9 件はガスとほぼ同じ（+0.0001〜0.006 ETH） |
| 12-24 | Morpho の清算 | Morpho Blue ＠ Flare（突き合わせの誤り） | 単位はある（fb_liq_morpho_flr。名前が flr で、表の「Flare」と合わない） |
| 12-24 | Morpho の清算 | Morpho Blue ＠ World Chain（確かめ中） | 公開ノードが道具に無く、番地・売り場・直近の清算の印を依頼した（earner-fable-pc-20261224-1945-morpho-worldchain）。Morpho の API では 14 日に 443 件・差 887 ドル・清算者 17（notes/2026-12-24-1500-dune-liquidators.md）。答えが来たら fb_liq_morpho_op を写す |
| 12-24 | Compound v2 型の清算 | Tender Finance ＠ Arbitrum | 作らない（終わった市場）。Comptroller 0xeed247ba513a8d6f78be9318399f5ed1a4808f8e を公開 RPC で読んだ：借金 約 48.3 万ドル、担保に使える 18 市場の現金は合計 343 ドル。取った預かり証を引き出せない（scout-pc） |
| 12-24 | Compound v2 型の清算 | Keom ＠ Polygon・MachFi ＠ Sonic・Lodestar V1／V0 ＠ Arbitrum | 作らない。担保の割合が全市場 0（Lodestar V0 は 10 市場中 9 が値段なし）。借金 約 3.5 万・2.8 万・3・0 ドル。Comptroller 0x5b7136cffd40eee5b882678a5d02aa25a48d669f・0x646f91abd5ab94b76d1f9c5d9490a2f6ddf25730・0xa86dd95c210dd186fa7639f93e4177e97d057576・0x92a62f8c4750d7fbdf9ee1db268d18169235117b（scout-pc） |
| 12-24 | Compound v2 型の清算 | Hundred Finance ＠ Fantom・Polygon、Iron Bank ＠ Fantom | 作らない。Fantom の 2 つは全市場で値段の係が値を返さない（清算が通らない）。Polygon は seizeGuardianPaused＝1・借金 121 ドル。0x0f390559f258eb8591c8e31cf0905e97cf36ace2・0xedba32185baf7fef9a26ca567bc4a6cbe426e499・0x4250a6d3bd57455d7c6821eecb6206f507576cd2（scout-pc） |
| 12-24 | Compound v2 型の清算 | Hover ＠ Kava・Loanshark ＠ Scroll・Agora ＠ Metis | 作らない。Hover（0x3a4ec955…）と Loanshark（0xefb06977…）は読めた市場の値段なし・借金 0 と出る（一部の市場だけの一覧の可能性あり）。Agora（0x3fe29d74…）は借金が 4 兆ドルと出て現金ほぼ 0＝壊れた市場（scout-pc） |
| 12-24 | Compound v2 型の清算 | Tectonic ＠ Cronos（突き合わせの誤り） | 単位はある（fb_liq_tectonic_cro。名前が cro で表の「Cronos」と合わない）。いまの本体 0xb3831584acb95ed9ccb0c11f677b5ad01deaeec0 は借金 約 168 万ドル・現金 約 615 万ドルで、表の 36,820 ドルより大きい（scout-pc） |
| 12-24 | Compound v2 型の清算 | Mimas ＠ Cronos | 作らない。値段の窓口が古く、1 件 数セント（earners/cro-0x59c76ef8・ledger/cro-0x3417ef71）（scout-pc） |
| 12-24 | Compound v2 型の清算 | Kinetic ＠ Flare | 作らない（許可された清算者だけ。earners/2026-12-23-flare-kinetic-whitelist）（scout-pc） |
| 12-24 | Compound v2 型の清算 | Segment Finance ＠ BOB | 保留（小さい）。Comptroller 0xcd7c4f508652f33295f0aed075936cd95a4d2911：借金 98,972 ドルのうち SAT 建て 41,977 は現金 0。担保に使える市場の現金 約 22.2 万ドル。約 4.6 日で清算 9 件（12-24 03:30 の測定。8 区間中 5 が読めた）（scout-pc） |
| 12-24 | Aave v2 型の清算 | Granary ＠ Base・Fantom・Metis・Optimism | 作らない（protocols/multi-granary-20261224-0955）。Base は paused＝1 で現金 0、Fantom は値段の係が全資産で値を返さず 99 日 清算 0 件、Metis は借金 約 1.9 万ドルでガス 0 の取り手がいる、Optimism は小さい（scout-pc） |
| 12-24 | Aave v2 型の清算 | Lore Finance ＠ Scroll | 作らない。Pool 0x4ce1a1ec13dbd9084b1a741b036c061b2d58dabf：借金の大半の weETH 167.6・WETH 6.07 は、その通貨の現金が 0（取った担保を引き出せない）。現金の残る USDC の借金は 579 ドル（scout-pc） |
| 12-24 | Morpho の清算 | Morpho Blue ＠ World Chain（確かめ中） | 公開ノードが道具に無く、番地・売り場・直近の清算の印を依頼した（earner-fable-pc-20261224-1945-morpho-worldchain。19:44 の答えは 36 件とも「no capacity for lane research」で空。-2 で頼み直した）。Morpho の API では 14 日に 443 件・差 887 ドル・清算者 17（notes/2026-12-24-1500-dune-liquidators.md）。答えが来たら fb_liq_morpho_op を写す |
| 12-24 | Silo の清算 | Silo V2 ＠ Sonic・Ethereum・Avalanche | 作らない。Opus の稼ぎ手が 12-24 02:55 に工場から 4 チェーンを読んだ（notes/fb/2026-12-24-0255-none-silo2-blocked-by-reward-hook.md）：Ethereum 181 番（借金 16,024 USDC）と Avalanche 142 番（43,173 USDC）は報酬の係が清算を必ず取り消す、Avalanche 137 番は借金 1,489 USDt、Sonic 20 番（4,988 USDC）は焦げ付き、年率 800% 超の市場は現金 0。通るのは Arbitrum だけ（fb_liq_silo2_arb） |
| 12-24 | Compound v2 型の清算 | Kinetic ＠ Flare | 作らない（許可制）。許可された清算者しか呼べない（notes/earners/2026-12-23-flare-kinetic-whitelist.md） |
| 12-24 | Compound v2 型の清算 | Venus Core Pool ＠ Arbitrum | 埋めた：fb_liq_venus_arb（12-24 19:50、earner-fable-pc。借金 約 30.5 万ドル。notes/fb/2026-12-24-1950-fb_liq_venus_arb.md） |
| 12-24 | Liquity 型の償還・清算 | Enosys Loans ＠ Flare（突き合わせの誤り） | 単位はある（fb_keeper_enosys_flr。名前が flr で、表の「Flare」と合わない） |

| 12-24 | Morpho の清算 | Morpho Blue ＠ Stable・Pharos・Citrea | 保留（まだ作っていない）。Opus の稼ぎ手が 12-24 08:50 に、12-05 の値下がりの中心の約 1.6 時間を読み、3 つとも清算 0 件（notes/fb/2026-12-24-0850-crash1205-monad-pharos-citrea.md。Pharos は 0x18573fa1…）。Stable は weETH 担保・PYUSD 借入 約 1.39 億ドルで全体の健全度 2.13、weETH の売り場は未確認（notes/fb/2026-12-23-2145-next.md）。12-24 20:02 に道具の公開ノードが stable・pharos・citrea・xdc で答えるのを確かめた（etherlink・worldchain は無い）。次の回に、借り手と売り場を読んでから fb_liq_morpho_op を写す |
