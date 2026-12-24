# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無いのは **184 行**。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,554,218,886 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| SparkLend | Ethereum | 1,624,958,168 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V3 | Plasma | 314,070,508 | fb_liq_aave3_plasma |
| Aave V3 | Base | 277,445,707 | live:liq_flash_l2_aave3_base |
| Aave V3 | Arbitrum | 256,237,025 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40、live:liq_flash_l2_aave3_arb |
| Aave V3 | Monad | 170,202,535 | **無し** |
| HyperLend Pooled | Hyperliquid L1 | 137,193,119 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,553,722 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Aave V3 | X Layer | 77,477,085 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,303,931 | fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,167,666 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V3 | Polygon | 35,081,632 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V3 | Optimism | 18,615,676 | fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,916,178 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,274,168（預かり） | **無し** |
| Hydration Lending | HydraDX | 14,164,689 | **無し** |
| RNT Lend | Polygon | 9,404,834 | fb_liq_aavefork_poly_15ec、live:liq_flash_l2_aave3_poly |
| Aave V3 | xDai | 8,905,509 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,682,085 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 5,097,947（預かり） | **無し** |
| Neverland | Monad | 4,191,487 | **無し** |
| YeiLend | Sei | 4,065,296 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,751,651 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,850,147 | **無し** |
| HypurrFi Pooled | Hyperliquid L1 | 1,817,308 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Sonic | 1,037,989 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 630,068 | **無し** |
| Kinza Finance | Binance | 554,740 | fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,768 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,116 | **無し** |
| Extra Finance Xlend | Base | 398,547 | live:liq_flash_l2_aave3_base |
| Mystic Finance Lending | Plume Mainnet | 267,256（預かり） | **無し** |
| Solera | Plume Mainnet | 267,253（預かり） | **無し** |
| Aave V3 | Scroll | 175,923 | fb_liq_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,780（預かり） | ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,612（預かり） | **無し** |
| SakeFinance | Soneium | 106,261 | **無し** |
| Colend Protocol | CORE | 93,745（預かり） | **無し** |
| HyperYield | Hyperliquid L1 | 65,164 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Amply Finance | Cronos zkEVM | 63,919 | **無し** |
| Aave V3 | zkSync Era | 57,545 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,186 | **無し** |
| Kaskad | Robinhood Chain | 54,511 | **無し** |
| Avalon Finance | Binance | 48,615 | fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 47,748 | **無し** |
| dTRINITY dLEND | Ethereum | 46,507（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Avalon Finance | Klaytn | 44,312 | **無し** |
| Seamless V1 | Base | 43,633 | live:liq_flash_l2_aave3_base |
| Superlend | Etherlink | 38,182（預かり） | **無し** |
| Extra Finance Xlend | Optimism | 37,007 | **無し** |
| ZeroLend Lending | Manta | 35,053（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,559 | live:liq_flash_l2_aave3_base |
| Avalon Finance | Merlin | 24,041（預かり） | **無し** |
| Avalon Finance | Bitlayer | 22,909 | **無し** |
| Aave V3 | Metis | 19,799 | **無し** |
| YLDR | Arbitrum | 17,366 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40、live:liq_flash_l2_aave3_arb |
| Vicuna Lending | Sonic | 15,058（預かり） | ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,007 | **無し** |
| Aave V3 | Soneium | 11,530 | **無し** |
| Avalon Finance | Plume Mainnet | 9,610 | **無し** |
| YLDR | Polygon | 8,605 | fb_liq_aavefork_poly_15ec、live:liq_flash_l2_aave3_poly |
| ZeroLend Lending | X Layer | 6,081（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,776 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40、live:liq_flash_l2_aave3_arb |
| BitFire | Mezo | 4,973 | **無し** |
| Kinza Finance | Op_Bnb | 4,629 | **無し** |
| U235 | Scroll | 4,457 | fb_liq_aave3_scroll |
| Hex Bond Lending | Pulse | 4,152 | **無し** |
| Zona | Robinhood Chain | 3,880 | **無し** |
| YLDR | Base | 2,573 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,414（預かり） | **無し** |
| Glyph | Fraxtal | 2,267 | **無し** |
| ZeroLend Lending | Linea | 1,804（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,729 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,358 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| YLDR | Ethereum | 1,156 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Solera | Hemi | 1,027（預かり） | **無し** |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,734,095 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,582,943 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,252,836 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 733,534 | **無し** |
| Granary Finance | Base | 367,844 | **無し** |
| KlayBank | Klaytn | 220,173 | **無し** |
| Harbor Market | Binance | 184,104 | fb_liq_aavefork_bsc_cb06 |
| Starlay Finance | Astar | 116,602（預かり） | **無し** |
| Granary Finance | Ethereum | 114,341 | fb_liq_aave2_eth |
| Radiant V2 | Arbitrum | 74,457 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 72,489 | fb_liq_aave2_eth |
| Radiant V1 | Arbitrum | 70,419 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,437 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,459 | **無し** |
| Radiant V2 | Base | 42,103 | **無し** |
| Sturdy V2 | Mode | 35,774 | **無し** |
| Lendle Pooled Markets | Mantle | 32,666 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,914 | fb_liq_aave2_eth |
| UwU Lend | Ethereum | 29,924 | fb_liq_aave2_eth |
| Lucky Peaches | Hemi | 23,762 | **無し** |
| Granary Finance | Metis | 19,791 | **無し** |
| Granary Finance | Optimism | 19,142 | **無し** |
| Molend | Mode | 15,746 | **無し** |
| Lucky Peaches | Hyperliquid L1 | 11,248 | **無し** |
| Meridian Lend | Taiko | 9,108 | **無し** |
| Zarban | Arbitrum | 8,835 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,239 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | **無し** |
| SiO2 Finance | Astar | 4,145 | **無し** |
| Lore Finance | Scroll | 4,073（預かり） | **無し** |
| Radiant V2 | Binance | 3,868 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,721 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Agave | xDai | 2,446 | fb_hold_aavefork_gnosis |
| Aurelius | Mantle | 2,426 | fb_liq_aavefork_mantle_d9a4 |
| Granary Finance | Fantom | 2,308 | **無し** |
| Sculptor Finance | Binance | 2,189 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,695 | fb_liq_aave2_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 187,381,393 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,991,448 | fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,511,319 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,689,397 | fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,287,444 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,672,798 | **無し** |
| Takara Lend | Sei | 2,832,617 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,296,659 | fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a |
| LayerBank | RSK | 1,060,135 | fb_liq_layerbank_rsk |
| LayerBank | Robinhood Chain | 856,037 | **無し** |
| Moonwell Lending | Ethereum | 846,399 | fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 786,814（預かり） | fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 587,147（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Venus Core Pool | Ethereum | 558,527 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | zkSync Era | 538,654 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 478,785 | **無し** |
| Iron Bank | Avalanche | 422,266 | fb_liq_benqi_avax |
| Fungify | Ethereum | 359,261 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 305,457 | **無し** |
| Segment Finance | Binance | 295,047 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Capyfi | LaChain Network | 223,752 | **無し** |
| Mendi Finance | Linea | 199,864 | fb_liq_mendi_linea |
| FilDA | Elastos | 180,243 | **無し** |
| Aurigami | Aurora | 172,041 | **無し** |
| JetFuel Finance | Binance | 150,682（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| ZebraDAO | Base | 142,998 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Moonwell Lending | Optimism | 137,175 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 106,831（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 96,866 | **無し** |
| Basic | IoTeX | 81,092 | **無し** |
| CREAM Lending | Binance | 77,478（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| ReactorFusion | zkSync Era | 72,235 | fb_liq_venus_zksync |
| Shoebill V2 | Manta | 65,211（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 62,666（預かり） | fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 60,499（預かり） | fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 59,625 | fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 51,934（預かり） | ds_arb_paper_ethereum |
| wefi | Boba | 51,873 | **無し** |
| dAMM Finance | Ethereum | 45,398 | fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,990 | **無し** |
| Keom Protocol | Polygon | 36,870 | **無し** |
| Tectonic | Cronos | 36,829 | **無し** |
| Hundred Finance | Arbitrum | 35,239（預かり） | **無し** |
| wefi | XDC | 28,395 | **無し** |
| MachFi | Sonic | 28,157 | **無し** |
| Bastion | Aurora | 27,717 | **無し** |
| Mimas Finance | Cronos | 25,103（預かり） | **無し** |
| ApeSwap Lending | Binance | 23,364 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Sorta Finance | Arbitrum | 22,751 | **無し** |
| Hundred Finance | Fantom | 20,021（預かり） | **無し** |
| Deepr Finance | IOTA EVM | 19,715 | **無し** |
| Inverse Finance Frontier | Ethereum | 19,355（預かり） | fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 17,163（預かり） | fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,260 | **無し** |
| Minterest | Mantle | 15,869 | **無し** |
| WanLend | Wanchain | 15,728 | **無し** |
| Aquarius Loan | Arbitrum | 15,091（預かり） | **無し** |
| Demeter | Binance | 14,793 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| WePiggy | Optimism | 13,715 | fb_liq_moonwell_op |
| WePiggy | Oasis | 13,287 | **無し** |
| Peridot | Binance | 12,913 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Vee Finance | Avalanche | 12,714（預かり） | fb_liq_benqi_avax |
| Hover | Kava | 12,600 | **無し** |
| FilDA | IoTeX | 11,892 | **無し** |
| Capyfi | World Chain | 11,869 | **無し** |
| Iron Bank | Optimism | 11,141 | fb_liq_moonwell_op |
| Cozy V1 | Ethereum | 10,329 | fb_liq_comp2_eth_de2a |
| Capyfi | Base | 10,320 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Venus Core Pool | Base | 9,946 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Sumer.money | Goat | 9,717 | **無し** |
| Sumer.money | Arbitrum | 9,272 | **無し** |
| Qubit | Binance | 8,859（預かり） | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| fMoney | Sonic | 8,837 | **無し** |
| Iron Bank | Fantom | 8,557（預かり） | **無し** |
| WePiggy | Arbitrum | 7,771 | **無し** |
| LendeXe Finance | Ethereum | 7,667 | fb_liq_comp2_eth_de2a |
| Sonne Finance | Base | 7,516 | cx_base_moonwell_repeat_window、fb_liq_comp2_base_fd68、fb_liq_moonwell_base |
| Loanshark Core | Scroll | 6,867 | **無し** |
| Strike | Ethereum | 6,845（預かり） | fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,763 | **無し** |
| Mesher | Klaytn | 5,395（預かり） | **無し** |
| Agora | Metis | 5,056（預かり） | **無し** |
| Segment Finance | Op_Bnb | 4,862 | **無し** |
| WePiggy | Ethereum | 4,640 | fb_liq_comp2_eth_de2a |
| FilDA | Bittorrent | 4,365 | **無し** |
| Lodestar V1 | Arbitrum | 4,311 | **無し** |
| MetaLend | Ronin | 3,502 | **無し** |
| Sumer.money | Berachain | 2,974 | **無し** |
| Tropykus RSK | RSK | 2,932 | fb_liq_layerbank_rsk |
| Qubit | Klaytn | 2,908（預かり） | **無し** |
| Hundred Finance | Polygon | 2,357（預かり） | **無し** |
| ENZO Finance | Bitlayer | 2,266 | **無し** |
| CREAM Lending | Polygon | 2,151 | **無し** |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,542 | **無し** |
| Lodestar V0 | Arbitrum | 1,437 | **無し** |
| CREAM Lending | Arbitrum | 1,429 | **無し** |
| Sumer.money | CORE | 1,336 | **無し** |
| Shoebill V2 | zkLink | 1,284 | **無し** |
| Venus Core Pool | Op_Bnb | 1,124 | **無し** |
| ZenoLend | ApeChain | 1,037（預かり） | **無し** |
| SolidLizard Lending | Arbitrum | 1,011 | **無し** |
| wefi | Linea | 1,008 | fb_liq_mendi_linea |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 405,741,780 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,170,448 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,723,842 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,897,758 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,101 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,765 | fb_auction_comet_multi |
| Compound V3 | Mantle | 52,449（預かり） | fb_auction_comet_multi |
| Compound V3 | Linea | 10,112 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,656,665,482 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,504,003,888 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 523,970,464 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,287,936 | **無し** |
| Morpho Blue | Arbitrum | 107,611,417 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | Arc | 73,671,784 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 72,858,602 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 70,214,032 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,459,461 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 30,899,712 | **無し** |
| Morpho Blue | Flare | 11,069,091 | **無し** |
| Morpho Blue | World Chain | 6,125,009 | **無し** |
| Morpho Blue | Katana | 4,104,834 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,320,890 | **無し** |
| Lido Lend | Ethereum | 1,823,407 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,646,902 | **無し** |
| Morpho Blue | Optimism | 740,833 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 602,011 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 393,111 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,104 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,766 | **無し** |
| Morpho Blue | Klaytn | 26,691 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,462 | **無し** |
| Morpho Blue | MegaETH | 1,517 | **無し** |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,133,281 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,070,371 | **無し** |
| Euler V2 | Sonic | 13,678,186 | **無し** |
| Euler V2 | Binance | 11,859,143 | **無し** |
| Euler V2 | Ethereum | 11,599,756 | cx_euler_eth_single_liquidator_scout |
| Euler V2 | Base | 3,104,878 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 459,352 | **無し** |
| Euler V2 | Plasma | 400,127 | **無し** |
| Poppie | Binance | 240,102（預かり） | **無し** |
| Euler V2 | Hyperliquid L1 | 173,840 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,404 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 108,083 | **無し** |
| Euler V2 | Berachain | 4,174 | **無し** |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,609 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,302,797（預かり） | **無し** |
| Silo V2 | Ethereum | 402,766 | **無し** |
| Silo V1 | Arbitrum | 339,762 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,234 | **無し** |
| Silo V1 | Ethereum | 35,637 | **無し** |
| Silo V1 | Optimism | 15,958 | **無し** |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 104,744,314（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 47,631,789（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,642,932（預かり） | **無し** |
| Enosys Loans | Flare | 2,723,493（預かり） | **無し** |
| LiquidLoans | Pulse | 1,545,066（預かり） | **無し** |
| Threshold thUSD | Ethereum | 1,047,413（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| POWERCITY Earn Protocol | Pulse | 798,884（預かり） | **無し** |
| JPY DeFi | Ethereum | 760,443（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Sable Finance | Binance | 390,621（預かり） | fb_redeem_lai_bsc |
| USDFC | Filecoin | 341,261（預かり） | **無し** |
| Incprinter | Pulse | 285,577（預かり） | **無し** |
| Gravita Protocol | Ethereum | 250,575（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Lybra V1 | Ethereum | 222,708（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Asymmetry USDaf | Ethereum | 217,055（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| PrismaLST | Ethereum | 191,635（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| xDollar | IoTeX | 174,293（預かり） | **無し** |
| Powercity Flex Protocol | Pulse | 163,511（預かり） | **無し** |
| Preon Finance | Arbitrum | 153,238（預かり） | **無し** |
| Ethos Reserve | Optimism | 134,961（預かり） | **無し** |
| DeFi Franc | Ethereum | 129,367（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| PolyQuity | Polygon | 89,476（預かり） | **無し** |
| Quill Finance | Scroll | 66,546（預かり） | **無し** |
| Nerite | Arbitrum | 42,768（預かり） | **無し** |
| Base Dollar | Base | 33,340（預かり） | cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window、cx_base_cbeth_weth_dust |
| Fluid Protocol | Fuel | 32,042（預かり） | **無し** |
| Lybra V2 | Ethereum | 27,843（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Fluity | Binance | 22,864（預かり） | fb_redeem_lai_bsc |
| Preon Finance | Polygon | 20,815（預かり） | **無し** |
| Meridian Finance | Telos | 18,115（預かり） | **無し** |
| Stabilize | Avalanche | 17,276（預かり） | **無し** |
| Vaultedge | Base | 16,251（預かり） | fb_redeem_base_6b29 |
| Raft | Ethereum | 13,012（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| MahaDAO Arth | Ethereum | 12,471（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| TopShelf | Binance | 11,535（預かり） | fb_redeem_lai_bsc |
| xDollar | Ethereum | 10,447（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| Teddy Cash | Avalanche | 9,297（預かり） | **無し** |
| Vesta Finance | Arbitrum | 7,692（預かり） | **無し** |
| xDollar | Arbitrum | 4,985（預かり） | **無し** |
| Gravita Protocol | Optimism | 4,177（預かり） | **無し** |
| zkUSD | Linea | 3,832（預かり） | fb_redeem_zkusd_linea |
| Money Protocol | RSK | 3,808（預かり） | **無し** |
| Alternity | Ethereum | 3,170（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |
| xDollar | Polygon | 2,601（預かり） | **無し** |
| Aurelius | Mantle | 2,426 | **無し** |
| xDollar | Avalanche | 2,198（預かり） | **無し** |
| TopShelf | Avalanche | 1,385（預かり） | **無し** |
| DeFi Dollar | Ethereum | 1,090（預かり） | fb_keeper_liquity2_eth、fb_liq_trove_eth、fb_redeem_etherfi_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,971,166 | **無し** |
| Dolomite | Arbitrum | 6,272,521 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,543,583 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,769 | **無し** |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 355,704,283 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,536,638 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,874,701 | **無し** |
| Fluid Lending | Base | 9,973,636 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 941,021 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,018,504（預かり） | **無し** |
| Beefy | Base | 10,752,055（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,359,437（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,656,150（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,666,420（預かり） | **無し** |
| Beefy | Monad | 3,630,379（預かり） | **無し** |
| Beefy | Polygon | 2,161,646（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,626,279（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,620,961（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,016,824（預かり） | **無し** |
| Beefy | Plasma | 961,722（預かり） | **無し** |
| Beefy | Hyperliquid L1 | 544,168（預かり） | **無し** |
| Beefy | Sonic | 109,890（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 92,898（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 49,652（預かり） | **無し** |
| Beefy | Linea | 44,182（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,227（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,698（預かり） | **無し** |
| Beefy | Sei | 15,086（預かり） | **無し** |
| Beefy | MegaETH | 14,673（預かり） | **無し** |
| Beefy | zkSync Era | 13,250（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,889（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,277（預かり） | **無し** |
| Beefy | Berachain | 4,054（預かり） | **無し** |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 302,111,391（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,762,376（預かり） | **無し** |
| Equilibria | Ethereum | 4,662,952（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 699,798（預かり） | **無し** |
| Equilibria | Binance | 183,213（預かり） | **無し** |
| Liquis | Ethereum | 141,456（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 119,508（預かり） | **無し** |
| Equilibria | Arbitrum | 34,844（預かり） | **無し** |
| Quoll | Binance | 2,030（預かり） | **無し** |
| Equilibria | Sonic | 1,075（預かり） | **無し** |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,654,343（預かり） | **無し** |
| Wombex Finance | Binance | 2,546（預かり） | **無し** |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,085,775（預かり） | **無し** |
| Reserve Protocol | Base | 3,301,596（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,571,728（預かり） | fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | **無し** |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,128,376（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 93,681（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 69,480（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,630,878（預かり） | **無し** |
| Lets Get HAI | Optimism | 660,842（預かり） | fb_auction_hai_op |
| H2Odata | Ethereum | 5,984（預かり） | **無し** |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,493,951（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 192,975（預かり） | **無し** |
| Arcadia V2 | Robinhood Chain | 152,513（預かり） | **無し** |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,856,645（預かり） | **無し** |
| Mento V3 | Celo | 490,361（預かり） | fb_keeper_mento_cdp_celo |

