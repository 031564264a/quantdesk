# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **78 行**（見て作らないと決めた・保留は 88 行）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,582,656,298 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,625,927,278 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,143,903 | fb_liq_aave3_plasma |
| Aave V3 | Base | 278,232,585 | live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 257,057,031 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,918,100 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 137,183,245 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 92,228,440 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,495,514 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,346,789 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,431,239 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,199,655 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,634,412 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,919,650 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,345,486（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,273,746 | **無し** |
| RNT Lend | Polygon | 9,407,030 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,902,520 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,684,644 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 4,986,727（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,210,332 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,115,630 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,759,622 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,840,057 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,809,053 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,040,252 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,718 | 見た（12-25 作らない） |
| Kinza Finance | Binance | 556,426 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,454 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,094 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 362,445 | live:liq_flash_l2_aave3_base |
| Solera | Plume Mainnet | 265,902（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,902（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,369 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 173,027（預かり） | ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,787（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,636 | fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 93,741（預かり） | 見た（12-25 作らない） |
| HyperYield | Hyperliquid L1 | 65,479 | 見た（12-25 作らない） |
| Amply Finance | Cronos zkEVM | 64,690 | 見た（12-25 単位あり） |
| Aave V3 | zkSync Era | 57,588 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,187 | **無し** |
| Kaskad | Robinhood Chain | 54,623 | **無し** |
| Avalon Finance | Binance | 50,158 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 48,033 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 47,173（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 45,023 | 見た（12-25 作らない） |
| Seamless V1 | Base | 43,788 | live:liq_flash_l2_aave3_base |
| Extra Finance Xlend | Optimism | 37,153 | live:liq_flash_l2_aave3_op |
| ZeroLend Lending | Manta | 35,147（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,765 | live:liq_flash_l2_aave3_base |
| Superlend | Etherlink | 28,961（預かり） | **無し** |
| Avalon Finance | Merlin | 26,723（預かり） | **無し** |
| Avalon Finance | Bitlayer | 23,598 | **無し** |
| Aave V3 | Metis | 19,820 | **無し** |
| YLDR | Arbitrum | 17,622 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,115（預かり） | ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,114 | **無し** |
| Aave V3 | Soneium | 11,558 | fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,761 | **無し** |
| YLDR | Polygon | 8,704 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,209（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,989 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 4,982 | **無し** |
| Kinza Finance | Op_Bnb | 4,647 | 見た（12-25 作らない） |
| U235 | Scroll | 4,462 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,230 | **無し** |
| Zona | Robinhood Chain | 3,881 | **無し** |
| YLDR | Base | 2,590 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,434（預かり） | **無し** |
| Glyph | Fraxtal | 2,274 | **無し** |
| ZeroLend Lending | Linea | 1,821（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,803 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,370 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,169 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,041（預かり） | **無し** |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,782,446 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,584,548 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,253,869 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 734,403 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 378,251 | fb_liq_aave2_radiant_base |
| KlayBank | Klaytn | 224,916 | **無し** |
| Harbor Market | Binance | 187,085 | fb_liq_aavefork_bsc_cb06 |
| Granary Finance | Ethereum | 117,304 | fb_liq_aave2_eth |
| Starlay Finance | Astar | 116,615（預かり） | **無し** |
| Radiant V2 | Arbitrum | 74,803 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 73,115 | fb_liq_aave2_eth |
| Radiant V1 | Arbitrum | 70,562 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,412 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,739 | **無し** |
| Radiant V2 | Base | 42,360 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,435 | **無し** |
| Lendle Pooled Markets | Mantle | 32,635 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth |
| UwU Lend | Ethereum | 29,947 | fb_liq_aave2_eth |
| Lucky Peaches | Hemi | 23,766 | **無し** |
| Granary Finance | Metis | 19,835 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,206 | 見た（12-24 作らない） |
| Molend | Mode | 15,925 | **無し** |
| Lucky Peaches | Hyperliquid L1 | 11,248 | **無し** |
| Meridian Lend | Taiko | 9,108 | **無し** |
| Zarban | Arbitrum | 8,840 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,322 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | **無し** |
| SiO2 Finance | Astar | 4,144 | **無し** |
| Lore Finance | Scroll | 4,081（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,891 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,773 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,487 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,445 | fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,336 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,197 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,722 | fb_liq_aave2_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 188,647,130 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,994,272 | fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,806,401 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,688,346 | fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,355,252 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,762,103 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,840,586 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,311,771 | fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a |
| LayerBank | RSK | 1,062,880 | fb_liq_layerbank_rsk |
| Moonwell Lending | Ethereum | 862,888 | fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 791,326（預かり） | fb_liq_comp2_eth_de2a |
| LayerBank | Robinhood Chain | 665,442 | fb_liq_layerbank_robinhood |
| BearnFi | Binance | 590,279（預かり） | 見た（12-25 貸し借りではない） |
| Venus Core Pool | Ethereum | 559,816 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | zkSync Era | 540,584 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 485,547 | 見た（12-24 作らない） |
| Iron Bank | Avalanche | 422,661 | 見た（12-25 作らない） |
| Fungify | Ethereum | 359,361 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 303,467 | fb_liq_venus_arb |
| Segment Finance | Binance | 299,016 | 見た（12-25 作らない） |
| Capyfi | LaChain Network | 223,752 | **無し** |
| Mendi Finance | Linea | 200,405 | fb_liq_mendi_linea |
| FilDA | Elastos | 180,243 | **無し** |
| Aurigami | Aurora | 172,769 | 見た（12-25 作らない） |
| JetFuel Finance | Binance | 154,422（預かり） | 見た（12-25 貸し借りではない） |
| ZebraDAO | Base | 143,113 | fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 135,866 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 107,156（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 98,398 | 見た（12-24 保留） |
| Basic | IoTeX | 80,192 | **無し** |
| CREAM Lending | Binance | 77,383（預かり） | **無し** |
| ReactorFusion | zkSync Era | 73,554 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 65,385（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 64,327（預かり） | fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 59,949 | fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 59,838（預かり） | fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 51,903（預かり） | ds_arb_paper_ethereum |
| wefi | Boba | 51,873 | **無し** |
| dAMM Finance | Ethereum | 45,421 | fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,935 | **無し** |
| Keom Protocol | Polygon | 36,987 | 見た（12-24 作らない） |
| Tectonic | Cronos | 36,897 | fb_liq_tectonic_cro |
| Hundred Finance | Arbitrum | 35,244（預かり） | **無し** |
| wefi | XDC | 28,549 | **無し** |
| MachFi | Sonic | 28,104 | 見た（12-24 作らない） |
| Bastion | Aurora | 27,971 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,312（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,592 | **無し** |
| Sorta Finance | Arbitrum | 22,781 | **無し** |
| Hundred Finance | Fantom | 20,052（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 19,930 | **無し** |
| Inverse Finance Frontier | Ethereum | 19,332（預かり） | fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 16,840（預かり） | fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,270 | **無し** |
| Minterest | Mantle | 15,915 | **無し** |
| Aquarius Loan | Arbitrum | 15,456（預かり） | **無し** |
| WanLend | Wanchain | 14,976 | **無し** |
| Demeter | Binance | 14,861 | **無し** |
| WePiggy | Optimism | 13,755 | **無し** |
| WePiggy | Oasis | 13,296 | **無し** |
| Peridot | Binance | 12,999 | **無し** |
| Vee Finance | Avalanche | 12,726（預かり） | **無し** |
| Hover | Kava | 12,600 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,869 | **無し** |
| FilDA | IoTeX | 11,423 | **無し** |
| Iron Bank | Optimism | 11,120 | **無し** |
| Capyfi | Base | 10,320 | fb_liq_comp2_base_fd68 |
| Cozy V1 | Ethereum | 10,316 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,950 | fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | **無し** |
| Sumer.money | Arbitrum | 9,272 | **無し** |
| fMoney | Sonic | 8,866 | **無し** |
| Iron Bank | Fantom | 8,575（預かり） | 見た（12-24 作らない） |
| WePiggy | Arbitrum | 7,777 | **無し** |
| Qubit | Binance | 7,771（預かり） | **無し** |
| LendeXe Finance | Ethereum | 7,740 | fb_liq_comp2_eth_de2a |
| Sonne Finance | Base | 7,517 | fb_liq_comp2_base_fd68 |
| Loanshark Core | Scroll | 6,870 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,846（預かり） | fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,772 | **無し** |
| Mesher | Klaytn | 5,560（預かり） | **無し** |
| Agora | Metis | 5,080（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,932 | **無し** |
| WePiggy | Ethereum | 4,697 | fb_liq_comp2_eth_de2a |
| Lodestar V1 | Arbitrum | 4,364 | 見た（12-24 作らない） |
| FilDA | Bittorrent | 4,351 | **無し** |
| MetaLend | Ronin | 3,511 | **無し** |
| Qubit | Klaytn | 3,025（預かり） | **無し** |
| Sumer.money | Berachain | 2,974 | **無し** |
| Tropykus RSK | RSK | 2,955 | **無し** |
| Hundred Finance | Polygon | 2,358（預かり） | 見た（12-24 作らない） |
| ENZO Finance | Bitlayer | 2,286 | **無し** |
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
| Compound V3 | Ethereum | 406,873,573 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,171,276 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,718,669 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,899,777 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,172 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,772 | fb_auction_comet_multi |
| Compound V3 | Mantle | 52,457（預かり） | fb_auction_comet_multi |
| Compound V3 | Linea | 10,113 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,662,184,259 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,511,726,106 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 535,992,078 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,302,921 | 見た（12-24 保留） |
| Morpho Blue | Arbitrum | 107,607,514 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | Arc | 74,675,621 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 71,173,287 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,983,479 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,002,283 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,424,607 | 見た（12-24 保留） |
| Morpho Blue | Flare | 11,221,279 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,181,210 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,108,325 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,321,941 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,834,145 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,588,267 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 742,678 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 600,832 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 376,249 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,105 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,765 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,696 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,461 | **無し** |
| Morpho Blue | MegaETH | 1,507 | **無し** |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,350,589 | fb_liq_euler_monad、fb_liq_euler_multi |
| Euler V2 | Avalanche | 17,096,499 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,734,547 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,847,906 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,490,167 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_multi |
| Euler V2 | Base | 3,144,333 | fb_liq_euler_base_c64f、fb_liq_euler_multi |
| Euler V2 | Unichain | 464,493 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,254 | fb_liq_euler_multi |
| Poppie | Binance | 191,107（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 174,177 | fb_liq_euler_hyperevm_f9bb、fb_liq_euler_multi |
| Euler V2 | Arbitrum | 148,242 | fb_liq_euler_arb_0a1e、fb_liq_euler_multi |
| Euler V2 | Linea | 109,207 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,265 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,501 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,296,614（預かり） | 見た（12-24 作らない） |
| Silo V2 | Ethereum | 402,737 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 339,377 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,412 | 見た（12-24 作らない） |
| Silo V1 | Ethereum | 76,429 | 見た（12-25 作らない） |
| Silo V1 | Optimism | 16,056 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 105,378,660（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 48,007,212（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,615,727（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,812,016（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,564,989（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,070,426（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| POWERCITY Earn Protocol | Pulse | 830,186（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 761,620（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Sable Finance | Binance | 395,761（預かり） | fb_redeem_lai_bsc |
| USDFC | Filecoin | 346,074（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 288,557（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 252,136（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Lybra V1 | Ethereum | 224,792（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Asymmetry USDaf | Ethereum | 217,188（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| PrismaLST | Ethereum | 197,178（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| xDollar | IoTeX | 174,344（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 166,505（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 152,616（預かり） | 見た（12-24 TroveManager） |
| Ethos Reserve | Optimism | 137,837（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 133,767（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| PolyQuity | Polygon | 89,560（預かり） | 見た（12-24 WMATIC の市場） |
| Quill Finance | Scroll | 66,560（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 43,377（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,350（預かり） | fb_redeem_base_6b29、cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window |
| Fluid Protocol | Fuel | 32,598（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,898（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Fluity | Binance | 23,555（預かり） | fb_redeem_lai_bsc |
| Preon Finance | Polygon | 20,811（預かり） | 見た（12-24 TroveManager） |
| Meridian Finance | Telos | 18,034（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,317（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,248（預かり） | fb_redeem_base_6b29 |
| Raft | Ethereum | 12,973（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| MahaDAO Arth | Ethereum | 12,635（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| TopShelf | Binance | 11,542（預かり） | fb_redeem_lai_bsc |
| xDollar | Ethereum | 10,471（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Teddy Cash | Avalanche | 9,340（預かり） | 見た（12-24 Trove 1 個） |
| Vesta Finance | Arbitrum | 7,833（預かり） | 見た（12-24 gOHM 1 個） |
| xDollar | Arbitrum | 4,972（預かり） | 見た（12-24 Trove 1 個） |
| Gravita Protocol | Optimism | 4,202（預かり） | 見た（12-24 WETH 1 個） |
| Money Protocol | RSK | 3,953（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,932（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,224（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| xDollar | Polygon | 2,595（預かり） | 見た（12-24 Trove 1 個） |
| Aurelius | Mantle | 2,487 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,200（預かり） | 見た（12-24 Trove 1 個） |
| TopShelf | Avalanche | 1,390（預かり） | 見た（12-24 Trove 1 個） |
| DeFi Dollar | Ethereum | 1,153（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,906,560 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,320,728 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,545,192 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,780 | **無し** |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 356,364,483 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,555,951 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,879,076 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 10,002,789 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 942,261 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,179,221（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,792,649（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,431,987（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,675,192（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,670,888（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,640,692（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,170,274（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,637,470（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,630,840（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,023,545（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 962,006（預かり） | 見た（12-25 作らない） |
| Beefy | Hyperliquid L1 | 544,696（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 110,234（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 93,412（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,252（預かり） | **無し** |
| Beefy | Linea | 44,576（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,385（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,789（預かり） | **無し** |
| Beefy | Sei | 15,195（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,569（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,382（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,905（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,316（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,158（預かり） | 見た（12-25 作らない） |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 306,535,810（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,791,982（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,703,840（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 707,081（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 184,178（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 144,952（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 122,026（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 34,917（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,029（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,075（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,744,905（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,555（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,156,764（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,350,435（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,621,294（預かり） | fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | 見た（12-25 作らない） |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,208,506（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 97,272（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 72,913（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,640,904（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 665,414（預かり） | fb_auction_hai_op |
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
| Mento V3 | Monad | 2,863,725（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 491,242（預かり） | fb_keeper_mento_cdp_celo |

