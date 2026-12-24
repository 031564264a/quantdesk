# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 325 行、うち単位が無いのは **165 行**。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,526,780,542 | fb_liq_aave2_eth、fb_liq_aave4_eth、fb_liq_aave4_ethena_eth |
| SparkLend | Ethereum | 1,617,307,328 | **無し** |
| Aave V3 | Plasma | 314,076,919 | **無し** |
| Aave V3 | Base | 276,124,026 | live:liq_flash_l2_aave3_base |
| Aave V3 | Arbitrum | 255,289,168 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40、live:liq_flash_l2_aave3_arb |
| Aave V3 | Monad | 170,188,115 | **無し** |
| HyperLend Pooled | Hyperliquid L1 | 136,531,978 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,408,319 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Aave V3 | X Layer | 77,458,662 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,252,682 | fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,085,412 | **無し** |
| Aave V3 | Polygon | 35,026,954 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V3 | Optimism | 18,519,348 | fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,917,246 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,292,876（預かり） | **無し** |
| Hydration Lending | HydraDX | 14,168,443 | **無し** |
| RNT Lend | Polygon | 9,401,787 | fb_liq_aavefork_poly_15ec、live:liq_flash_l2_aave3_poly |
| Aave V3 | xDai | 8,880,583 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,683,115 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 5,075,072（預かり） | **無し** |
| Neverland | Monad | 4,200,361 | **無し** |
| YeiLend | Sei | 4,048,335 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,730,200 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,845,746 | **無し** |
| HypurrFi Pooled | Hyperliquid L1 | 1,803,383 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Sonic | 1,035,575 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 630,056 | **無し** |
| Kinza Finance | Binance | 553,570 | fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,690 | **無し** |
| Avalon Finance | Pharos | 448,109 | **無し** |
| Extra Finance Xlend | Base | 358,833 | live:liq_flash_l2_aave3_base |
| Mystic Finance Lending | Plume Mainnet | 267,241（預かり） | **無し** |
| Solera | Plume Mainnet | 267,241（預かり） | **無し** |
| Aave V3 | Scroll | 175,412 | **無し** |
| dTRINITY dLEND | Sonic | 174,529（預かり） | ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,604（預かり） | **無し** |
| Colend Protocol | CORE | 93,745（預かり） | **無し** |
| SakeFinance | Soneium | 91,789 | **無し** |
| HyperYield | Hyperliquid L1 | 65,164 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Amply Finance | Cronos zkEVM | 63,919 | **無し** |
| Aave V3 | zkSync Era | 57,481 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,184 | **無し** |
| Kaskad | Robinhood Chain | 54,381 | **無し** |
| Avalon Finance | Binance | 48,186 | fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 47,744 | **無し** |
| dTRINITY dLEND | Ethereum | 45,995（預かり） | **無し** |
| Avalon Finance | Klaytn | 43,887 | **無し** |
| Seamless V1 | Base | 43,452 | live:liq_flash_l2_aave3_base |
| Superlend | Etherlink | 38,182（預かり） | **無し** |
| Extra Finance Xlend | Optimism | 36,792 | **無し** |
| ZeroLend Lending | Manta | 35,053（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,225 | live:liq_flash_l2_aave3_base |
| Avalon Finance | Merlin | 24,365（預かり） | **無し** |
| Avalon Finance | Bitlayer | 22,684 | **無し** |
| Aave V3 | Metis | 19,800 | **無し** |
| YLDR | Arbitrum | 17,366 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40、live:liq_flash_l2_aave3_arb |
| Vicuna Lending | Sonic | 15,058（預かり） | ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,007 | **無し** |
| Aave V3 | Soneium | 11,530 | **無し** |
| Avalon Finance | Plume Mainnet | 9,570 | **無し** |
| YLDR | Polygon | 8,605 | fb_liq_aavefork_poly_15ec、live:liq_flash_l2_aave3_poly |
| ZeroLend Lending | X Layer | 6,081（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,743 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40、live:liq_flash_l2_aave3_arb |
| BitFire | Mezo | 4,962 | **無し** |
| Kinza Finance | Op_Bnb | 4,623 | **無し** |
| U235 | Scroll | 4,368 | **無し** |
| Hex Bond Lending | Pulse | 4,111 | **無し** |
| Zona | Robinhood Chain | 3,880 | **無し** |
| YLDR | Base | 2,573 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,414（預かり） | **無し** |
| Glyph | Fraxtal | 2,219 | **無し** |
| ZeroLend Lending | Linea | 1,804（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,725 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,347 | **無し** |
| YLDR | Ethereum | 1,156 | **無し** |
| Solera | Hemi | 1,024（預かり） | **無し** |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,707,170 | fb_liq_aave2_eth、fb_liq_aave4_eth、fb_liq_aave4_ethena_eth |
| Aave V2 | Polygon | 1,582,126 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,252,548 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 731,632 | **無し** |
| Granary Finance | Base | 367,844 | **無し** |
| KlayBank | Klaytn | 220,173 | **無し** |
| Harbor Market | Binance | 184,104 | fb_liq_aavefork_bsc_cb06 |
| Starlay Finance | Astar | 116,602（預かり） | **無し** |
| Granary Finance | Ethereum | 114,341 | fb_liq_aave2_eth |
| Radiant V2 | Arbitrum | 74,147 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 71,907 | fb_liq_aave2_eth |
| Radiant V1 | Arbitrum | 70,419 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,597 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,459 | **無し** |
| Radiant V2 | Base | 41,970 | **無し** |
| Sturdy V2 | Mode | 35,774 | **無し** |
| Lendle Pooled Markets | Mantle | 32,240 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,914 | fb_liq_aave2_eth |
| UwU Lend | Ethereum | 29,924 | fb_liq_aave2_eth |
| Lucky Peaches | Hemi | 23,755 | **無し** |
| Granary Finance | Metis | 19,791 | **無し** |
| Granary Finance | Optimism | 19,142 | **無し** |
| Molend | Mode | 15,746 | **無し** |
| Lucky Peaches | Hyperliquid L1 | 11,242 | **無し** |
| Meridian Lend | Taiko | 9,108 | **無し** |
| Zarban | Arbitrum | 8,835 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,239 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | **無し** |
| SiO2 Finance | Astar | 4,143 | **無し** |
| Lore Finance | Scroll | 4,073（預かり） | **無し** |
| Radiant V2 | Binance | 3,848 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,721 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Agave | xDai | 2,447 | fb_hold_aavefork_gnosis |
| Aurelius | Mantle | 2,426 | fb_liq_aavefork_mantle_d9a4 |
| Granary Finance | Fantom | 2,308 | **無し** |
| Sculptor Finance | Binance | 2,189 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,695 | fb_liq_aave2_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 187,324,798 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,988,533 | fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,520,828 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,683,994 | fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,253,686 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,663,215 | **無し** |
| Takara Lend | Sei | 2,824,367 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,296,659 | fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a |
| LayerBank | RSK | 1,060,653 | fb_liq_layerbank_rsk |
| LayerBank | Robinhood Chain | 868,188 | **無し** |
| Moonwell Lending | Ethereum | 841,454 | fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 785,458（預かり） | fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 587,808（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Venus Core Pool | Ethereum | 556,000 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | zkSync Era | 535,878 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 478,785 | **無し** |
| Iron Bank | Avalanche | 420,820 | fb_liq_benqi_avax |
| Fungify | Ethereum | 357,998 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 305,160 | **無し** |
| Segment Finance | Binance | 292,963 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Capyfi | LaChain Network | 223,752 | **無し** |
| Mendi Finance | Linea | 199,228 | fb_liq_mendi_linea |
| FilDA | Elastos | 180,240 | **無し** |
| Aurigami | Aurora | 170,842 | **無し** |
| JetFuel Finance | Binance | 150,682（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| ZebraDAO | Base | 141,961 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Moonwell Lending | Optimism | 136,543 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 106,831（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 96,673 | **無し** |
| Basic | IoTeX | 90,503 | **無し** |
| CREAM Lending | Binance | 76,741（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| ReactorFusion | zkSync Era | 72,235 | fb_liq_venus_zksync |
| Shoebill V2 | Manta | 63,922（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 62,666（預かり） | fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 59,625 | fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 59,533（預かり） | fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 51,934（預かり） | ds_arb_paper_ethereum |
| wefi | Boba | 51,869 | **無し** |
| dAMM Finance | Ethereum | 45,398 | fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,563 | **無し** |
| Keom Protocol | Polygon | 36,870 | **無し** |
| Tectonic | Cronos | 36,820 | **無し** |
| Hundred Finance | Arbitrum | 35,129（預かり） | **無し** |
| wefi | XDC | 28,770 | **無し** |
| MachFi | Sonic | 28,280 | **無し** |
| Bastion | Aurora | 27,614 | **無し** |
| Mimas Finance | Cronos | 25,103（預かり） | **無し** |
| ApeSwap Lending | Binance | 23,364 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Sorta Finance | Arbitrum | 22,649 | **無し** |
| Hundred Finance | Fantom | 19,814（預かり） | **無し** |
| Deepr Finance | IOTA EVM | 19,715 | **無し** |
| Inverse Finance Frontier | Ethereum | 19,249（預かり） | fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 16,940（預かり） | fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,129 | **無し** |
| Minterest | Mantle | 15,869 | **無し** |
| WanLend | Wanchain | 15,728 | **無し** |
| Aquarius Loan | Arbitrum | 15,091（預かり） | **無し** |
| Demeter | Binance | 14,666 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| WePiggy | Optimism | 13,699 | fb_liq_moonwell_op |
| WePiggy | Oasis | 13,285 | **無し** |
| FilDA | IoTeX | 13,239 | **無し** |
| Peridot | Binance | 12,913 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Vee Finance | Avalanche | 12,696（預かり） | fb_liq_benqi_avax |
| Hover | Kava | 12,600 | **無し** |
| Capyfi | World Chain | 11,869 | **無し** |
| Iron Bank | Optimism | 10,957 | fb_liq_moonwell_op |
| Capyfi | Base | 10,320 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Cozy V1 | Ethereum | 10,263 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,941 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Sumer.money | Goat | 9,717 | **無し** |
| Sumer.money | Arbitrum | 9,272 | **無し** |
| Qubit | Binance | 8,859（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| fMoney | Sonic | 8,725 | **無し** |
| Iron Bank | Fantom | 8,403（預かり） | **無し** |
| WePiggy | Arbitrum | 7,769 | **無し** |
| LendeXe Finance | Ethereum | 7,667 | fb_liq_comp2_eth_de2a |
| Sonne Finance | Base | 7,506 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Loanshark Core | Scroll | 6,840 | **無し** |
| QIELend | QIE | 6,763 | **無し** |
| Strike | Ethereum | 6,759（預かり） | fb_liq_comp2_eth_de2a |
| Mesher | Klaytn | 5,395（預かり） | **無し** |
| Agora | Metis | 5,056（預かり） | **無し** |
| Segment Finance | Op_Bnb | 4,857 | **無し** |
| WePiggy | Ethereum | 4,624 | fb_liq_comp2_eth_de2a |
| FilDA | Bittorrent | 4,355 | **無し** |
| Lodestar V1 | Arbitrum | 4,311 | **無し** |
| MetaLend | Ronin | 3,502 | **無し** |
| Sumer.money | Berachain | 2,974 | **無し** |
| Tropykus RSK | RSK | 2,932 | fb_liq_layerbank_rsk |
| Qubit | Klaytn | 2,908（預かり） | **無し** |
| Hundred Finance | Polygon | 2,353（預かり） | **無し** |
| ENZO Finance | Bitlayer | 2,266 | **無し** |
| CREAM Lending | Polygon | 2,140 | **無し** |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,554 | **無し** |
| Lodestar V0 | Arbitrum | 1,435 | **無し** |
| CREAM Lending | Arbitrum | 1,429 | **無し** |
| Sumer.money | CORE | 1,336 | **無し** |
| Shoebill V2 | zkLink | 1,255 | **無し** |
| Venus Core Pool | Op_Bnb | 1,124 | **無し** |
| ZenoLend | ApeChain | 1,010（預かり） | **無し** |
| wefi | Linea | 1,008 | fb_liq_mendi_linea |
| SolidLizard Lending | Arbitrum | 1,007 | **無し** |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 404,762,282 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,157,052 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,693,710 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,886,194 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,078 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,597 | fb_auction_comet_multi |
| Compound V3 | Mantle | 52,432（預かり） | fb_auction_comet_multi |
| Compound V3 | Linea | 10,112 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,653,318,469 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,503,585,803 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 518,766,048 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,272,531 | **無し** |
| Morpho Blue | Arbitrum | 107,611,065 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | X Layer | 76,716,110 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Arc | 73,673,124 | fb_liq_morpho_arc |
| Morpho Blue | Monad | 70,168,924 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,455,939 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 30,889,160 | **無し** |
| Morpho Blue | Flare | 11,067,254 | **無し** |
| Morpho Blue | World Chain | 6,121,668 | **無し** |
| Morpho Blue | Katana | 4,103,915 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,320,890 | **無し** |
| Lido Lend | Ethereum | 1,805,794 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,616,832 | **無し** |
| Morpho Blue | Optimism | 712,963 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,934 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 391,447 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,104 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,765 | **無し** |
| Morpho Blue | Klaytn | 26,688 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,464 | **無し** |
| Morpho Blue | MegaETH | 1,513 | **無し** |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,033,196 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,069,793 | **無し** |
| Euler V2 | Sonic | 13,564,757 | **無し** |
| Euler V2 | Binance | 11,859,713 | **無し** |
| Euler V2 | Ethereum | 11,582,184 | cx_euler_eth_single_liquidator_scout |
| Euler V2 | Base | 3,085,027 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 455,340 | **無し** |
| Euler V2 | Plasma | 400,098 | **無し** |
| Poppie | Binance | 239,415（預かり） | **無し** |
| Euler V2 | Hyperliquid L1 | 173,743 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,383 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 107,210 | **無し** |
| Euler V2 | Berachain | 4,150 | **無し** |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,575 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,298,562（預かり） | **無し** |
| Silo V2 | Ethereum | 402,758 | **無し** |
| Silo V1 | Arbitrum | 336,745 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,203 | **無し** |
| Silo V1 | Ethereum | 37,069 | **無し** |
| Silo V1 | Optimism | 15,901 | **無し** |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 103,759,183（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 47,154,950（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,573,543（預かり） | **無し** |
| Enosys Loans | Flare | 2,728,717（預かり） | **無し** |
| LiquidLoans | Pulse | 1,507,398（預かり） | **無し** |
| Threshold thUSD | Ethereum | 1,037,821（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| POWERCITY Earn Protocol | Pulse | 810,260（預かり） | **無し** |
| JPY DeFi | Ethereum | 758,794（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Sable Finance | Binance | 388,273（預かり） | fb_redeem_lai_bsc |
| USDFC | Filecoin | 340,108（預かり） | **無し** |
| Incprinter | Pulse | 292,516（預かり） | **無し** |
| Gravita Protocol | Ethereum | 248,245（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Lybra V1 | Ethereum | 221,915（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Asymmetry USDaf | Ethereum | 217,007（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| PrismaLST | Ethereum | 191,635（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Powercity Flex Protocol | Pulse | 167,477（預かり） | **無し** |
| xDollar | IoTeX | 153,495（預かり） | **無し** |
| Preon Finance | Arbitrum | 150,526（預かり） | **無し** |
| Ethos Reserve | Optimism | 134,961（預かり） | **無し** |
| DeFi Franc | Ethereum | 129,367（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| PolyQuity | Polygon | 89,476（預かり） | **無し** |
| Quill Finance | Scroll | 65,083（預かり） | **無し** |
| Nerite | Arbitrum | 42,768（預かり） | **無し** |
| Base Dollar | Base | 33,340（預かり） | cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window、cx_base_cbeth_weth_dust |
| Fluid Protocol | Fuel | 32,042（預かり） | **無し** |
| Lybra V2 | Ethereum | 27,185（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Fluity | Binance | 22,864（預かり） | fb_redeem_lai_bsc |
| Preon Finance | Polygon | 20,792（預かり） | **無し** |
| Meridian Finance | Telos | 18,115（預かり） | **無し** |
| Stabilize | Avalanche | 17,144（預かり） | **無し** |
| Vaultedge | Base | 16,117（預かり） | fb_redeem_base_6b29 |
| Raft | Ethereum | 12,758（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| MahaDAO Arth | Ethereum | 12,471（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| TopShelf | Binance | 11,342（預かり） | fb_redeem_lai_bsc |
| xDollar | Ethereum | 10,302（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Teddy Cash | Avalanche | 9,098（預かり） | **無し** |
| Vesta Finance | Arbitrum | 7,692（預かり） | **無し** |
| xDollar | Arbitrum | 4,884（預かり） | **無し** |
| Gravita Protocol | Optimism | 4,138（預かり） | **無し** |
| zkUSD | Linea | 3,832（預かり） | fb_redeem_zkusd_linea |
| Money Protocol | RSK | 3,808（預かり） | **無し** |
| Alternity | Ethereum | 3,170（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| xDollar | Polygon | 2,565（預かり） | **無し** |
| Aurelius | Mantle | 2,426 | **無し** |
| xDollar | Avalanche | 2,159（預かり） | **無し** |
| TopShelf | Avalanche | 1,361（預かり） | **無し** |
| DeFi Dollar | Ethereum | 1,090（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,955,190 | **無し** |
| Dolomite | Arbitrum | 6,229,706 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,543,404 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,751 | **無し** |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 353,629,976 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,475,092 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,873,407 | **無し** |
| Fluid Lending | Base | 9,972,290 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 939,236 | fb_liq_fluid_poly |

