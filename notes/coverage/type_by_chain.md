# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **105 行**（見て作らないと決めた・保留は 67 行）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,576,078,246 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,624,545,753 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,098,465 | fb_liq_aave3_plasma |
| Aave V3 | Base | 277,973,699 | live:liq_flash_l2_aave3_base |
| Aave V3 | Arbitrum | 255,997,472 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,902,263 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 137,291,462 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,849,768 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,499,808 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,312,693 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,407,189 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,134,604 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,644,084 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,919,274 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,314,566（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,198,713 | **無し** |
| RNT Lend | Polygon | 9,406,997 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,903,092 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,683,617 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 5,059,438（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,205,291 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,107,960 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,758,124 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,842,944 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,800,741 | **無し** |
| Aave V3 | Sonic | 1,039,734 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,714 | 見た（12-25 作らない） |
| Kinza Finance | Binance | 556,158 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,781 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,085 | **無し** |
| Extra Finance Xlend | Base | 379,543 | live:liq_flash_l2_aave3_base |
| Solera | Plume Mainnet | 265,900（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,900（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,095 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,827（預かり） | ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,773（預かり） | **無し** |
| SakeFinance | Soneium | 106,276 | fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 93,741（預かり） | **無し** |
| HyperYield | Hyperliquid L1 | 65,479 | **無し** |
| Amply Finance | Cronos zkEVM | 64,292 | **無し** |
| Aave V3 | zkSync Era | 57,573 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,184 | **無し** |
| Kaskad | Robinhood Chain | 54,576 | **無し** |
| Avalon Finance | Binance | 49,303 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 47,994 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 46,648（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 44,245 | 見た（12-25 作らない） |
| Seamless V1 | Base | 43,868 | live:liq_flash_l2_aave3_base |
| Extra Finance Xlend | Optimism | 37,135 | live:liq_flash_l2_aave3_op |
| ZeroLend Lending | Manta | 35,175（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,954 | live:liq_flash_l2_aave3_base |
| Superlend | Etherlink | 28,203（預かり） | **無し** |
| Avalon Finance | Merlin | 24,115（預かり） | **無し** |
| Avalon Finance | Bitlayer | 23,256 | **無し** |
| Aave V3 | Metis | 19,808 | **無し** |
| YLDR | Arbitrum | 17,445 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,067（預かり） | ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,114 | **無し** |
| Aave V3 | Soneium | 11,541 | fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,696 | **無し** |
| YLDR | Polygon | 8,634 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,206（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,878 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 4,982 | **無し** |
| Kinza Finance | Op_Bnb | 4,646 | 見た（12-25 作らない） |
| U235 | Scroll | 4,462 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,200 | **無し** |
| Zona | Robinhood Chain | 3,881 | **無し** |
| YLDR | Base | 2,579 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,427（預かり） | **無し** |
| Glyph | Fraxtal | 2,274 | **無し** |
| ZeroLend Lending | Linea | 1,812（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,772 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,373 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,160 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,036（預かり） | **無し** |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,766,939 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,584,027 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,253,565 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 734,233 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 378,251 | 見た（12-24 作らない） |
| KlayBank | Klaytn | 224,916 | **無し** |
| Harbor Market | Binance | 187,085 | fb_liq_aavefork_bsc_cb06 |
| Granary Finance | Ethereum | 117,304 | fb_liq_aave2_eth |
| Starlay Finance | Astar | 116,615（預かり） | **無し** |
| Radiant V2 | Arbitrum | 74,837 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 73,270 | fb_liq_aave2_eth |
| Radiant V1 | Arbitrum | 70,509 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,885 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,646 | **無し** |
| Radiant V2 | Base | 42,342 | **無し** |
| Sturdy V2 | Mode | 36,131 | **無し** |
| Lendle Pooled Markets | Mantle | 32,635 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth |
| UwU Lend | Ethereum | 29,947 | fb_liq_aave2_eth |
| Lucky Peaches | Hemi | 23,766 | **無し** |
| Granary Finance | Metis | 19,835 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,206 | 見た（12-24 作らない） |
| Molend | Mode | 15,849 | **無し** |
| Lucky Peaches | Hyperliquid L1 | 11,248 | **無し** |
| Meridian Lend | Taiko | 9,108 | **無し** |
| Zarban | Arbitrum | 8,838 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,322 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | **無し** |
| SiO2 Finance | Astar | 4,144 | **無し** |
| Lore Finance | Scroll | 4,081（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,890 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,753 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,457 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,445 | fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,336 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,197 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,709 | fb_liq_aave2_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 188,288,918 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,989,331 | fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,703,025 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,691,193 | fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,365,519 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,674,926 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,838,733 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,311,771 | fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a |
| LayerBank | RSK | 1,062,615 | fb_liq_layerbank_rsk |
| Moonwell Lending | Ethereum | 863,946 | fb_liq_comp2_eth_de2a |
| LayerBank | Robinhood Chain | 832,111 | **無し** |
| Rari Capital | Ethereum | 788,117（預かり） | fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 589,701（預かり） | **無し** |
| Venus Core Pool | Ethereum | 560,446 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | zkSync Era | 540,382 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 482,443 | 見た（12-24 作らない） |
| Iron Bank | Avalanche | 422,661 | **無し** |
| Fungify | Ethereum | 359,361 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 303,274 | fb_liq_venus_arb |
| Segment Finance | Binance | 296,964 | **無し** |
| Capyfi | LaChain Network | 223,752 | **無し** |
| Mendi Finance | Linea | 200,463 | fb_liq_mendi_linea |
| FilDA | Elastos | 180,243 | **無し** |
| Aurigami | Aurora | 172,582 | **無し** |
| JetFuel Finance | Binance | 151,946（預かり） | **無し** |
| ZebraDAO | Base | 143,113 | fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 135,824 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 107,035（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 98,291 | 見た（12-24 保留） |
| Basic | IoTeX | 80,192 | **無し** |
| CREAM Lending | Binance | 77,383（預かり） | **無し** |
| ReactorFusion | zkSync Era | 72,893 | **無し** |
| Shoebill V2 | Manta | 65,385（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 63,343（預かり） | fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 59,838（預かり） | fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 59,744 | fb_liq_comp2_eth_de2a |
| wefi | Boba | 51,873 | **無し** |
| Ape Finance | Ethereum | 51,862（預かり） | ds_arb_paper_ethereum |
| dAMM Finance | Ethereum | 45,411 | fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,935 | **無し** |
| Keom Protocol | Polygon | 36,987 | 見た（12-24 作らない） |
| Tectonic | Cronos | 36,869 | fb_liq_tectonic_cro |
| Hundred Finance | Arbitrum | 35,244（預かり） | **無し** |
| wefi | XDC | 28,549 | **無し** |
| MachFi | Sonic | 28,104 | 見た（12-24 作らない） |
| Bastion | Aurora | 27,907 | **無し** |
| Mimas Finance | Cronos | 25,197（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,468 | **無し** |
| Sorta Finance | Arbitrum | 22,781 | **無し** |
| Hundred Finance | Fantom | 20,052（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 19,903 | **無し** |
| Inverse Finance Frontier | Ethereum | 19,332（預かり） | fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 16,840（預かり） | fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,270 | **無し** |
| Minterest | Mantle | 15,886 | **無し** |
| WanLend | Wanchain | 15,799 | **無し** |
| Aquarius Loan | Arbitrum | 15,271（預かり） | **無し** |
| Demeter | Binance | 14,861 | **無し** |
| WePiggy | Optimism | 13,754 | **無し** |
| WePiggy | Oasis | 13,293 | **無し** |
| Peridot | Binance | 12,999 | **無し** |
| Vee Finance | Avalanche | 12,726（預かり） | **無し** |
| Hover | Kava | 12,600 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,869 | **無し** |
| FilDA | IoTeX | 11,423 | **無し** |
| Iron Bank | Optimism | 11,120 | **無し** |
| Capyfi | Base | 10,320 | fb_liq_comp2_base_fd68 |
| Cozy V1 | Ethereum | 10,316 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,952 | fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | **無し** |
| Sumer.money | Arbitrum | 9,272 | **無し** |
| fMoney | Sonic | 8,866 | **無し** |
| Iron Bank | Fantom | 8,575（預かり） | 見た（12-24 作らない） |
| WePiggy | Arbitrum | 7,776 | **無し** |
| LendeXe Finance | Ethereum | 7,710 | fb_liq_comp2_eth_de2a |
| Qubit | Binance | 7,620（預かり） | **無し** |
| Sonne Finance | Base | 7,517 | fb_liq_comp2_base_fd68 |
| Loanshark Core | Scroll | 6,870 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,846（預かり） | fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,768 | **無し** |
| Mesher | Klaytn | 5,419（預かり） | **無し** |
| Agora | Metis | 5,042（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,913 | **無し** |
| WePiggy | Ethereum | 4,674 | fb_liq_comp2_eth_de2a |
| FilDA | Bittorrent | 4,351 | **無し** |
| Lodestar V1 | Arbitrum | 4,320 | 見た（12-24 作らない） |
| MetaLend | Ronin | 3,511 | **無し** |
| Sumer.money | Berachain | 2,974 | **無し** |
| Tropykus RSK | RSK | 2,955 | **無し** |
| Qubit | Klaytn | 2,930（預かり） | **無し** |
| Hundred Finance | Polygon | 2,358（預かり） | 見た（12-24 作らない） |
| ENZO Finance | Bitlayer | 2,270 | **無し** |
| CREAM Lending | Polygon | 2,154 | **無し** |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,544 | **無し** |
| Lodestar V0 | Arbitrum | 1,438 | **無し** |
| CREAM Lending | Arbitrum | 1,429 | **無し** |
| Sumer.money | CORE | 1,336 | **無し** |
| Shoebill V2 | zkLink | 1,284 | **無し** |
| Venus Core Pool | Op_Bnb | 1,125 | **無し** |
| ZenoLend | ApeChain | 1,036（預かり） | **無し** |
| SolidLizard Lending | Arbitrum | 1,011 | **無し** |
| wefi | Linea | 1,008 | **無し** |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 406,889,844 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,170,760 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,718,302 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,899,191 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,159 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,786 | fb_auction_comet_multi |
| Compound V3 | Mantle | 52,448（預かり） | fb_auction_comet_multi |
| Compound V3 | Linea | 10,113 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,660,066,058 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,511,200,668 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 536,172,572 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,282,702 | 見た（12-24 保留） |
| Morpho Blue | Arbitrum | 107,621,780 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | Arc | 73,671,589 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 71,028,367 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,944,106 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 39,993,389 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,431,957 | 見た（12-24 保留） |
| Morpho Blue | Flare | 11,179,855 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,137,132 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,107,576 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,321,941 | **無し** |
| Lido Lend | Ethereum | 1,840,591 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,611,426 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 742,336 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 602,029 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 376,769 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,105 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,759 | **無し** |
| Morpho Blue | Klaytn | 26,692 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,457 | **無し** |
| Morpho Blue | MegaETH | 1,510 | **無し** |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,184,529 | fb_liq_euler_monad、fb_liq_euler_multi |
| Euler V2 | Avalanche | 17,079,660 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,714,466 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,843,089 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,475,652 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_multi |
| Euler V2 | Base | 3,089,784 | fb_liq_euler_base_c64f、fb_liq_euler_multi |
| Euler V2 | Unichain | 460,603 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,181 | fb_liq_euler_multi |
| Poppie | Binance | 190,945（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 174,030 | fb_liq_euler_hyperevm_f9bb、fb_liq_euler_multi |
| Euler V2 | Arbitrum | 148,203 | fb_liq_euler_arb_0a1e、fb_liq_euler_multi |
| Euler V2 | Linea | 108,358 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,212 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,549 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,301,217（預かり） | 見た（12-24 作らない） |
| Silo V2 | Ethereum | 402,747 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 339,552 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,284 | 見た（12-24 作らない） |
| Silo V1 | Ethereum | 76,416 | **無し** |
| Silo V1 | Optimism | 16,047 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 105,758,582（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 47,937,214（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,545,560（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,778,731（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,564,681（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,060,501（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| POWERCITY Earn Protocol | Pulse | 810,699（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 760,999（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Sable Finance | Binance | 395,295（預かり） | fb_redeem_lai_bsc |
| USDFC | Filecoin | 345,883（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 284,015（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 253,039（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Lybra V1 | Ethereum | 224,004（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Asymmetry USDaf | Ethereum | 217,183（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| PrismaLST | Ethereum | 194,988（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| xDollar | IoTeX | 174,344（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 166,505（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 152,616（預かり） | 見た（12-24 TroveManager） |
| Ethos Reserve | Optimism | 137,837（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 131,023（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| PolyQuity | Polygon | 89,560（預かり） | 見た（12-24 WMATIC の市場） |
| Quill Finance | Scroll | 66,560（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 43,377（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 33,674（預かり） | fb_redeem_base_6b29、cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window |
| Fluid Protocol | Fuel | 32,598（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,898（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Fluity | Binance | 23,555（預かり） | fb_redeem_lai_bsc |
| Preon Finance | Polygon | 20,811（預かり） | 見た（12-24 TroveManager） |
| Meridian Finance | Telos | 17,940（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,317（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,248（預かり） | fb_redeem_base_6b29 |
| Raft | Ethereum | 12,973（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| MahaDAO Arth | Ethereum | 12,635（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| TopShelf | Binance | 11,542（預かり） | fb_redeem_lai_bsc |
| xDollar | Ethereum | 10,471（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Teddy Cash | Avalanche | 9,340（預かり） | 見た（12-24 Trove 1 個） |
| Vesta Finance | Arbitrum | 7,833（預かり） | 見た（12-24 gOHM 1 個） |
| xDollar | Arbitrum | 4,972（預かり） | 見た（12-24 Trove 1 個） |
| Gravita Protocol | Optimism | 4,199（預かり） | 見た（12-24 WETH 1 個） |
| zkUSD | Linea | 3,894（預かり） | fb_redeem_zkusd_linea |
| Money Protocol | RSK | 3,856（預かり） | 見た（12-24 借金 2,208・担保 ） |
| Alternity | Ethereum | 3,195（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| xDollar | Polygon | 2,595（預かり） | 見た（12-24 Trove 1 個） |
| Aurelius | Mantle | 2,457 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,200（預かり） | 見た（12-24 Trove 1 個） |
| TopShelf | Avalanche | 1,390（預かり） | 見た（12-24 Trove 1 個） |
| DeFi Dollar | Ethereum | 1,153（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,970,262 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,302,611 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,544,319 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,779 | **無し** |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 356,660,940 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,585,335 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,878,475 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 10,023,842 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 942,103 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,140,654（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,814,860（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,423,208（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,682,318（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,669,101（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,639,226（預かり） | **無し** |
| Beefy | Polygon | 2,167,842（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,636,387（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,626,271（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,024,122（預かり） | **無し** |
| Beefy | Plasma | 961,777（預かり） | **無し** |
| Beefy | Hyperliquid L1 | 545,800（預かり） | **無し** |
| Beefy | Sonic | 110,199（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 93,488（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,009（預かり） | **無し** |
| Beefy | Linea | 44,626（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,385（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,775（預かり） | **無し** |
| Beefy | Sei | 15,174（預かり） | **無し** |
| Beefy | MegaETH | 14,603（預かり） | **無し** |
| Beefy | zkSync Era | 13,394（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,903（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,309（預かり） | **無し** |
| Beefy | Berachain | 4,103（預かり） | **無し** |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 304,742,367（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,778,674（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,730,023（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 700,352（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 184,148（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 143,467（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 120,996（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 34,908（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,029（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,075（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,787,051（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,554（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,084,634（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,300,758（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,587,208（預かり） | fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | **無し** |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,191,425（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 95,655（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 71,346（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,646,671（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 665,080（預かり） | fb_auction_hai_op |
| H2Odata | Ethereum | 6,063（預かり） | **無し** |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,636,026（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 195,016（預かり） | 見た（12-24 作らない） |
| Arcadia V2 | Robinhood Chain | 155,403（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,867,554（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 491,755（預かり） | fb_keeper_mento_cdp_celo |

