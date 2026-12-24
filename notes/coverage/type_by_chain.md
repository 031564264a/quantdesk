# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **11 行**（見て作らないと決めた・保留は 78 行）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,526,780,542 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,617,307,328 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,076,919 | fb_liq_aave3_plasma |
| Aave V3 | Base | 276,124,026 | live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 255,289,168 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 170,188,115 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 136,531,978 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,408,319 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,458,662 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,252,682 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,085,412 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,026,954 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,519,348 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,917,246 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,292,876（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,168,443 | 見た（12-24 EVM に契約を置けるの） |
| RNT Lend | Polygon | 9,401,787 | live:liq_flash_l2_aave3_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Aave V3 | xDai | 8,880,583 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,683,115 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 5,075,072（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,200,361 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,048,335 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,730,200 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,845,746 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,803,383 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,035,575 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 630,056 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 553,570 | live:liq_flash_l2_aave3_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Aave V3 | Celo | 456,690 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,109 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 358,833 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Mystic Finance Lending | Plume Mainnet | 267,241（預かり） | 見た（12-25 Aave 型ではない） |
| Solera | Plume Mainnet | 267,241（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 175,412 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,529（預かり） | ds_scout_liq_aave_sonic、ds_xvenue_split_multichain、fb_liq_euler_multi |
| dTRINITY dLEND | Fraxtal | 150,604（預かり） | 見た（12-25 単位あり） |
| Colend Protocol | CORE | 93,745（預かり） | 見た（12-25 作らない） |
| SakeFinance | Soneium | 91,789 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| HyperYield | Hyperliquid L1 | 65,164 | 見た（12-25 作らない） |
| Amply Finance | Cronos zkEVM | 63,919 | 見た（12-25 単位あり） |
| Aave V3 | zkSync Era | 57,481 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,184 | **無し** |
| Kaskad | Robinhood Chain | 54,381 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 48,186 | live:liq_flash_l2_aave3_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Kaskad | Igra | 47,744 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 45,995（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 43,887 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 43,452 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Superlend | Etherlink | 38,182（預かり） | fb_liq_aavefork_superlend_etherlink |
| Extra Finance Xlend | Optimism | 36,792 | live:liq_flash_l2_aave3_op、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ZeroLend Lending | Manta | 35,053（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,225 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Avalon Finance | Merlin | 24,365（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Avalon Finance | Bitlayer | 22,684 | 見た（12-24 Pool 0xea5c9） |
| Aave V3 | Metis | 19,800 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,366 | live:liq_flash_l2_aave3_arb、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Vicuna Lending | Sonic | 15,058（預かり） | ds_scout_liq_aave_sonic、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Rhombus Protocol | Klaytn | 14,007 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,530 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,570 | **無し** |
| YLDR | Polygon | 8,605 | live:liq_flash_l2_aave3_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ZeroLend Lending | X Layer | 6,081（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,743 | live:liq_flash_l2_aave3_arb、ds_xvenue_split_multichain、fb_auction_comet_multi |
| BitFire | Mezo | 4,962 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,623 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,368 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,111 | 見た（12-24 清算は許可制） |
| Zona | Robinhood Chain | 3,880 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,573 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ZeroLend Lending | Hemi | 2,414（預かり） | 見た（12-24 Pool 0xdb7e0） |
| Glyph | Fraxtal | 2,219 | 見た（12-24 Aave v2 型） |
| ZeroLend Lending | Linea | 1,804（預かり） | fb_liq_aave3_linea、fb_auction_comet_multi、fb_liq_euler_multi |
| Avalon Finance | Base | 1,725 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Kinza Finance | Ethereum | 1,347 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,156 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,024（預かり） | **無し** |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,707,170 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,582,126 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,252,548 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 731,632 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 367,844 | fb_liq_aave2_radiant_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| KlayBank | Klaytn | 220,173 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 184,104 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_aavefork_bsc_cb06 |
| Starlay Finance | Astar | 116,602（預かり） | 見た（12-24 fb_liq_starl） |
| Granary Finance | Ethereum | 114,341 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Radiant V2 | Arbitrum | 74,147 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Radiant V2 | Ethereum | 71,907 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Radiant V1 | Arbitrum | 70,419 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Moola Market | Celo | 57,597 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,459 | 見た（12-25 作らない） |
| Radiant V2 | Base | 41,970 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 35,774 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 32,240 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,914 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| UwU Lend | Ethereum | 29,924 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Lucky Peaches | Hemi | 23,755 | 見た（12-25 作らない） |
| Granary Finance | Metis | 19,791 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,142 | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Molend | Mode | 15,746 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,242 | 見た（12-25 作らない） |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,835 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Granary Finance | Arbitrum | 4,239 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,143 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,073（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,848 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,721 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Agave | xDai | 2,447 | fb_hold_aavefork_gnosis |
| Aurelius | Mantle | 2,426 | fb_liq_aavefork_mantle_d9a4 |
| Granary Finance | Fantom | 2,308 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,189 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,695 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 187,324,798 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,988,533 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Benqi Lending | Avalanche | 26,520,828 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,683,994 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Moonwell Lending | Base | 8,253,686 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,663,215 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,824,367 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,296,659 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| LayerBank | RSK | 1,060,653 | fb_liq_layerbank_rsk |
| LayerBank | Robinhood Chain | 868,188 | fb_liq_layerbank_robinhood |
| Moonwell Lending | Ethereum | 841,454 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Rari Capital | Ethereum | 785,458（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| BearnFi | Binance | 587,808（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Venus Core Pool | Ethereum | 556,000 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Venus Core Pool | zkSync Era | 535,878 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 478,785 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Iron Bank | Avalanche | 420,820 | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Fungify | Ethereum | 357,998 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Venus Core Pool | Arbitrum | 305,160 | fb_liq_venus_arb |
| Segment Finance | Binance | 292,963 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Capyfi | LaChain Network | 223,752 | **無し** |
| Mendi Finance | Linea | 199,228 | fb_liq_mendi_linea |
| FilDA | Elastos | 180,240 | **無し** |
| Aurigami | Aurora | 170,842 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 150,682（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| ZebraDAO | Base | 141,961 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Moonwell Lending | Optimism | 136,543 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 106,831（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 96,673 | fb_liq_comp2_segment_bob |
| Basic | IoTeX | 90,503 | fb_liq_comp2_basic_iotex |
| CREAM Lending | Binance | 76,741（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| ReactorFusion | zkSync Era | 72,235 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 63,922（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 62,666（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Mesher | Ethereum | 59,625 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Iron Bank | Ethereum | 59,533（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Ape Finance | Ethereum | 51,934（預かり） | ds_arb_paper_ethereum |
| wefi | Boba | 51,869 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,398 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| wefi | Polygon | 40,563 | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Keom Protocol | Polygon | 36,870 | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Tectonic | Cronos | 36,820 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,129（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| wefi | XDC | 28,770 | **無し** |
| MachFi | Sonic | 28,280 | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Bastion | Aurora | 27,614 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,103（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,364 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Sorta Finance | Arbitrum | 22,649 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Hundred Finance | Fantom | 19,814（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 19,715 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,249（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Onyx Protocol | Ethereum | 16,940（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Torches | Kucoin | 16,129 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,869 | 見た（12-24 全 8 市場で） |
| WanLend | Wanchain | 15,728 | **無し** |
| Aquarius Loan | Arbitrum | 15,091（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Demeter | Binance | 14,666 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| WePiggy | Optimism | 13,699 | ds_xvenue_split_multichain、fb_auction_comet_multi |
| WePiggy | Oasis | 13,285 | 見た（12-24 担保の割合が全部 0） |
| FilDA | IoTeX | 13,239 | fb_liq_comp2_basic_iotex |
| Peridot | Binance | 12,913 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Vee Finance | Avalanche | 12,696（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Hover | Kava | 12,600 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,869 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 10,957 | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Capyfi | Base | 10,320 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Cozy V1 | Ethereum | 10,263 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Venus Core Pool | Base | 9,941 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Qubit | Binance | 8,859（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| fMoney | Sonic | 8,725 | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Iron Bank | Fantom | 8,403（預かり） | 見た（12-24 作らない） |
| WePiggy | Arbitrum | 7,769 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| LendeXe Finance | Ethereum | 7,667 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Sonne Finance | Base | 7,506 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Loanshark Core | Scroll | 6,840 | 見た（12-24 作らない） |
| QIELend | QIE | 6,763 | 見た（12-24 0x69a31e3d36） |
| Strike | Ethereum | 6,759（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Mesher | Klaytn | 5,395（預かり） | **無し** |
| Agora | Metis | 5,056（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,857 | 見た（12-24 全 5 市場が値段なし） |
| WePiggy | Ethereum | 4,624 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| FilDA | Bittorrent | 4,355 | **無し** |
| Lodestar V1 | Arbitrum | 4,311 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| MetaLend | Ronin | 3,502 | 見た（12-24 借金 2 ドル・担保の割） |
| Sumer.money | Berachain | 2,974 | fb_liq_euler_multi、fb_liq_sumer_bera |
| Tropykus RSK | RSK | 2,932 | 見た（12-24 中の値段では借金 386） |
| Qubit | Klaytn | 2,908（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Hundred Finance | Polygon | 2,353（預かり） | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ENZO Finance | Bitlayer | 2,266 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,140 | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Shoebill V2 | WEMIX | 1,554 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,435 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| CREAM Lending | Arbitrum | 1,429 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Sumer.money | CORE | 1,336 | **無し** |
| Shoebill V2 | zkLink | 1,255 | **無し** |
| Venus Core Pool | Op_Bnb | 1,124 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,010（預かり） | 見た（12-24 借金 98,470 ドル） |
| wefi | Linea | 1,008 | fb_auction_comet_multi、fb_liq_euler_multi |
| SolidLizard Lending | Arbitrum | 1,007 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 404,762,282 | fb_auction_comet_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Compound V3 | Arbitrum | 15,157,052 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,693,710 | fb_auction_comet_multi、ds_xvenue_split_multichain |
| Compound V3 | Optimism | 1,886,194 | fb_auction_comet_multi、ds_xvenue_split_multichain |
| Compound V3 | Polygon | 950,078 | fb_auction_comet_multi、ds_xvenue_split_multichain |
| Compound V3 | Unichain | 56,597 | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Compound V3 | Mantle | 52,432（預かり） | 見た（12-24 同じく CHAINS に） |
| Compound V3 | Linea | 10,112 | fb_auction_comet_multi、fb_liq_euler_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,653,318,469 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,503,585,803 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 518,766,048 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,272,531 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 107,611,065 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | X Layer | 76,716,110 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Arc | 73,673,124 | fb_liq_morpho_arc |
| Morpho Blue | Monad | 70,168,924 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,455,939 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 30,889,160 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,067,254 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,121,668 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,103,915 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,320,890 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,805,794 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,616,832 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 712,963 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,934 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 391,447 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,104 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,765 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,688 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,464 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,513 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,033,196 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,069,793 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,564,757 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,859,713 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,582,184 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_multi |
| Euler V2 | Base | 3,085,027 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 455,340 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,098 | fb_liq_euler_multi |
| Poppie | Binance | 239,415（預かり） | fb_liq_euler_multi、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Euler V2 | Hyperliquid L1 | 173,743 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,383 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 107,210 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,150 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,575 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,298,562（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,758 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Silo V1 | Arbitrum | 336,745 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,203 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 37,069 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Silo V1 | Optimism | 15,901 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 103,759,183（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 47,154,950（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,573,543（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,728,717（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,507,398（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,037,821（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| POWERCITY Earn Protocol | Pulse | 810,260（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 758,794（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| Sable Finance | Binance | 388,273（預かり） | fb_redeem_lai_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| USDFC | Filecoin | 340,108（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 292,516（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 248,245（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| Lybra V1 | Ethereum | 221,915（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| Asymmetry USDaf | Ethereum | 217,007（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| PrismaLST | Ethereum | 191,635（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| Powercity Flex Protocol | Pulse | 167,477（預かり） | fb_keeper_powercity_pls |
| xDollar | IoTeX | 153,495（預かり） | 見た（12-24 Trove 3 個） |
| Preon Finance | Arbitrum | 150,526（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Ethos Reserve | Optimism | 134,961（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| DeFi Franc | Ethereum | 129,367（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| PolyQuity | Polygon | 89,476（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Quill Finance | Scroll | 65,083（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 42,768（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 33,340（預かり） | fb_redeem_base_6b29、cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window |
| Fluid Protocol | Fuel | 32,042（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,185（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| Fluity | Binance | 22,864（預かり） | fb_redeem_lai_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Preon Finance | Polygon | 20,792（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Meridian Finance | Telos | 18,115（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,144（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,117（預かり） | fb_redeem_base_6b29、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Raft | Ethereum | 12,758（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| MahaDAO Arth | Ethereum | 12,471（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| TopShelf | Binance | 11,342（預かり） | fb_redeem_lai_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| xDollar | Ethereum | 10,302（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| Teddy Cash | Avalanche | 9,098（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Vesta Finance | Arbitrum | 7,692（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| xDollar | Arbitrum | 4,884（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Gravita Protocol | Optimism | 4,138（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| zkUSD | Linea | 3,832（預かり） | fb_redeem_zkusd_linea |
| Money Protocol | RSK | 3,808（預かり） | 見た（12-24 借金 2,208・担保 ） |
| Alternity | Ethereum | 3,170（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |
| xDollar | Polygon | 2,565（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Aurelius | Mantle | 2,426 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,159（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi |
| TopShelf | Avalanche | 1,361（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi |
| DeFi Dollar | Ethereum | 1,090（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、ds_xvenue_split_multichain |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,955,190 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Dolomite | Arbitrum | 6,229,706 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,543,404 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,751 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 353,629,976 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,475,092 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,873,407 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 9,972,290 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 939,236 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 29,907,386（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Beefy | Base | 10,738,428（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,340,657（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,633,193（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,651,999（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,630,014（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,156,241（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,621,760（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,617,600（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,014,259（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 961,468（預かり） | fb_liq_euler_multi |
| Beefy | Hyperliquid L1 | 542,645（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 109,637（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 92,813（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 49,652（預かり） | 見た（12-25 作らない） |
| Beefy | Linea | 43,935（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 39,297（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,698（預かり） | 見た（12-25 型が違う） |
| Beefy | Sei | 14,975（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,585（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,150（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,842（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,266（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,000（預かり） | fb_liq_euler_multi |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax、ds_xvenue_split_multichain、fb_liq_euler_multi |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 301,022,729（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_keeper_vlcvx_kick_eth |
| Convex Finance | Fraxtal | 4,748,650（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,581,130（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_keeper_vlcvx_kick_eth |
| Convex Finance | Arbitrum | 697,071（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Equilibria | Binance | 181,721（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Liquis | Ethereum | 141,456（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_keeper_vlcvx_kick_eth |
| Convex Finance | Polygon | 118,701（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Equilibria | Arbitrum | 34,699（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Quoll | Binance | 2,049（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Equilibria | Sonic | 1,075（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,604,964（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Wombex Finance | Binance | 2,546（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,028,227（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Reserve Protocol | Base | 3,276,969（預かり） | fb_auction_folio_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Reserve Protocol | Binance | 1,563,405（預かり） | fb_auction_folio_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Reserve Protocol | Arbitrum | 8,017（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,038,993（預かり） | fb_keeper_ripcord_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Index Coop | Arbitrum | 91,994（預かり） | fb_keeper_ripcord_arb、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Index Coop | Base | 68,625（預かり） | fb_keeper_ripcord_base、ds_xvenue_split_multichain、fb_auction_comet_multi |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,615,540（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Lets Get HAI | Optimism | 654,917（預かり） | fb_auction_hai_op、ds_xvenue_split_multichain、fb_auction_comet_multi |
| H2Odata | Ethereum | 5,984（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,493,951（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 192,975（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Arcadia V2 | Robinhood Chain | 152,513（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,862,867（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 491,434（預かり） | fb_keeper_mento_cdp_celo |

