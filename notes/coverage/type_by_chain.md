# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ測り、見込みの票（kind は port、tools/prospect.py）が通るものだけ作る（12-31 オーナー決定「はい、変えていいです」。前は通るかを測らずに埋めていた）。通らない行は、数字と見直す条件を type_by_chain_skip.md に書く。
合計 376 行、うち単位が無くまだ見ていないのは **0 行**（見て作らないと決めた・保留は 121 行）。ほかに、止めた単位しか無い行が 22 行（止めた理由が今も正しいかを、大きい順に読み直す。戻すときは、見込みの票が要る）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,643,651,408 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,645,927,265 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,394,838 | fb_liq_aave3_plasma |
| Aave V3 | Base | 278,875,103 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 257,847,941 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,957,963 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 135,547,499 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,640,092 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,453,082 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,497,718 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 42,214,007 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,260,820 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,671,919 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,920,489 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Hydration Lending | HydraDX | 14,419,550 | 見た（12-24 EVM に契約を置けるの） |
| Mystic Finance Lending | Flare | 14,354,068（預かり） | 見た（12-25 Flare は単位あり） |
| RNT Lend | Polygon | 9,406,977 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,910,552 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,696,262 | fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4、fb_liq_aave_mantle |
| Mystic Finance Lending | Citrea | 5,136,665（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,254,799 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,099,123 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,775,973 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,830,841 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,809,437 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,044,751 | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,871 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 556,334 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,468 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,107 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 320,756 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| Solera | Plume Mainnet | 265,939（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,938（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 177,024 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,872（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,842（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,556 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 95,413（預かり） | 見た（12-25 作らない） |
| HyperYield | Hyperliquid L1 | 65,915 | 見た（12-25 作らない） |
| Aave V3 | zkSync Era | 57,673 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,193 | 見た（12-25 保留） |
| Kaskad | Robinhood Chain | 54,700 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 50,042 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| dTRINITY dLEND | Ethereum | 47,272（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Kaskad | Igra | 47,150 | fb_liq_aavefork_kaskad_igra |
| Avalon Finance | Klaytn | 46,056 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 43,888 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| Avalon Finance | Merlin | 40,061（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Amply Finance | Cronos zkEVM | 37,858 | 見た（12-25 単位あり） |
| Extra Finance Xlend | Optimism | 37,353 | live:liq_flash_l2_aave3_op |
| Seamless V2 | Base | 35,059 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Manta | 34,972（預かり） | 止めた単位だけ：fb_liq_aavefork_manta_2f9b |
| Superlend | Etherlink | 23,595（預かり） | 止めた単位だけ：fb_liq_aavefork_superlend_etherlink |
| Avalon Finance | Bitlayer | 23,459 | 見た（12-24 Pool 0xea5c9） |
| Aave V3 | Metis | 19,856 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,643 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,138（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,460 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,595 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,736 | 見た（12-25 作らない） |
| YLDR | Polygon | 8,709 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,165（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,943 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 5,001 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,644 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,598 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,147 | fb_liq_aave3_copy_pls |
| Zona | Robinhood Chain | 3,884 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,594 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,464（預かり） | 見た（12-24 Pool 0xdb7e0） |
| Glyph | Fraxtal | 2,342 | 見た（12-24 Aave v2 型） |
| Avalon Finance | Base | 1,779 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Linea | 1,671（預かり） | fb_liq_aave3_linea |
| Kinza Finance | Ethereum | 1,373 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,173 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,046（預かり） | 見た（12-25 作らない） |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,809,250 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,585,687 | fb_liq_aave2_curve_poly、live:liq_flash_l2_aave3_poly、fb_liq_aave2_loop_poly |
| Aave V2 | Avalanche | 1,255,250 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 734,241 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 386,847 | fb_liq_aave2_radiant_base |
| KlayBank | Klaytn | 225,482 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 193,615 | fb_liq_aavefork_bsc_cb06 |
| Granary Finance | Ethereum | 120,006 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Starlay Finance | Astar | 116,636（預かり） | 見た（12-24 fb_liq_starl） |
| Radiant V2 | Arbitrum | 74,980 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 73,846 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V1 | Arbitrum | 70,530 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,361 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 53,066 | 見た（12-25 作らない） |
| Radiant V2 | Base | 42,483 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,605 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 33,754 | 止めた単位だけ：fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| UwU Lend | Ethereum | 29,996 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Lucky Peaches | Hemi | 23,790 | 見た（12-25 作らない） |
| Granary Finance | Metis | 19,846 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,260 | 見た（12-24 作らない） |
| Molend | Mode | 16,054 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,265 | 見た（12-25 作らない） |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,840 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,414 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,147 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,087（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,902 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,808 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,526 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,453 | 止めた単位だけ：fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,382 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,199 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,733 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |

## Compound v2 型の清算（103 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 190,405,196 | 止めた単位だけ：ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,997,852 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,853,083 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,688,010 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,380,804 | fb_govexec_moonwell_multi、fb_liq_moonwell_base、fb_liq_moonwell_split_base |
| Kinetic | Flare | 5,748,586 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,819,938 | 止めた単位だけ：fb_hold_comp2_sei |
| Drops | Ethereum | 1,333,626 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,134,577 | fb_liq_capyfi_eth |
| LayerBank | Robinhood Chain | 1,103,482 | fb_liq_layerbank_robinhood |
| LayerBank | RSK | 1,061,154 | fb_liq_layerbank_rsk |
| Moonwell Lending | Ethereum | 867,636 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 787,934（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 590,493（預かり） | 見た（12-25 貸し借りではない） |
| Venus Core Pool | Ethereum | 561,695 | fb_liq_venus_eth |
| Venus Core Pool | zkSync Era | 542,725 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 490,428 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Iron Bank | Avalanche | 424,481 | 見た（12-25 fb_redeem_sp） |
| Fungify | Ethereum | 360,983 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 303,691 | fb_liq_venus_arb |
| Segment Finance | Binance | 299,322 | 見た（12-25 作らない） |
| Mendi Finance | Linea | 199,142 | fb_liq_mendi_linea |
| FilDA | Elastos | 182,144 | fb_liq_comp2_filda_esc |
| Aurigami | Aurora | 173,745 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 156,237（預かり） | 見た（12-25 貸し借りではない） |
| ZebraDAO | Base | 144,179 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 136,724 | fb_govexec_moonwell_multi、fb_liq_moonwell_op |
| Yam Finance | Ethereum | 107,465（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 98,323 | fb_liq_comp2_segment_bob |
| CREAM Lending | Binance | 78,539（預かり） | 見た（12-24 全 47 市場で担保の割） |
| Basic | IoTeX | 78,013 | fb_liq_comp2_basic_iotex |
| ReactorFusion | zkSync Era | 74,647 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 66,063（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 64,521（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 61,040 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 60,707（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 52,880（預かり） | 止めた単位だけ：ds_arb_paper_ethereum |
| wefi | Boba | 51,878 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,423 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| wefi | Polygon | 41,461 | fb_liq_comp2_easyfi_poly、fb_liq_comp2_old_poly |
| Keom Protocol | Polygon | 37,121 | fb_liq_comp2_easyfi_poly、fb_liq_comp2_old_poly |
| Tectonic | Cronos | 36,885 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,333（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | XDC | 28,787 | 見た（12-25 作らない） |
| MachFi | Sonic | 28,117 | 見た（12-24 作らない） |
| Bastion | Aurora | 28,043 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,412（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,626 | 見た（12-24 全 10 市場が値段なし） |
| Sorta Finance | Arbitrum | 22,931 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Hundred Finance | Fantom | 20,396（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 20,245 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,483（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 18,389（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,358 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,962 | 見た（12-24 全 8 市場で） |
| WanLend | Wanchain | 15,811 | fb_liq_comp2_wanlend_wan |
| Aquarius Loan | Arbitrum | 15,665（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Demeter | Binance | 15,290 | 見た（12-24 借金 14,930 ドル） |
| WePiggy | Optimism | 13,724 | 見た（12-25 作らない） |
| WePiggy | Oasis | 13,299 | 見た（12-24 担保の割合が全部 0） |
| Peridot | Binance | 13,021 | 見た（12-24 借金 11,665 ドル） |
| Vee Finance | Avalanche | 12,751（預かり） | 見た（12-25 作らない） |
| Hover | Kava | 12,599 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,838 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 11,330 | 見た（12-25 作らない） |
| Capyfi | Base | 10,481 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Cozy V1 | Ethereum | 10,413 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,955 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| FilDA | IoTeX | 9,619 | fb_liq_comp2_basic_iotex |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、fb_liq_sumer_arb |
| fMoney | Sonic | 8,998 | 見た（12-24 0xd41e9fa6ec） |
| Iron Bank | Fantom | 8,789（預かり） | 見た（12-24 作らない） |
| LendeXe Finance | Ethereum | 7,780 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| WePiggy | Arbitrum | 7,777 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Qubit | Binance | 7,754（預かり） | 見た（12-25 作らない） |
| Sonne Finance | Base | 7,520 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| QIELend | QIE | 7,057 | 見た（12-24 0x69a31e3d36） |
| Loanshark Core | Scroll | 6,895 | 見た（12-24 作らない） |
| Mesher | Klaytn | 5,502（預かり） | 見た（12-25 作らない） |
| Agora | Metis | 5,037（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,986 | 見た（12-24 全 5 市場が値段なし） |
| WePiggy | Ethereum | 4,683 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Lodestar V1 | Arbitrum | 4,514 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| FilDA | Bittorrent | 4,371 | fb_liq_comp2_filda_btt |
| MetaLend | Ronin | 3,521 | 見た（12-24 借金 2 ドル・担保の割） |
| Tropykus RSK | RSK | 2,981 | 見た（12-24 中の値段では借金 386） |
| Sumer.money | Berachain | 2,974 | fb_liq_sumer_bera |
| Qubit | Klaytn | 2,964（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Strike | Ethereum | 2,746（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Hundred Finance | Polygon | 2,361（預かり） | fb_liq_comp2_easyfi_poly、fb_liq_comp2_old_poly |
| ENZO Finance | Bitlayer | 2,284 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,169 | fb_liq_comp2_easyfi_poly、fb_liq_comp2_old_poly |
| Minterest | Ethereum | 1,728 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,530 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,442 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| CREAM Lending | Arbitrum | 1,434 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Sumer.money | CORE | 1,336 | 見た（12-25 作らない） |
| Shoebill V2 | zkLink | 1,318 | 見た（12-25 作らない） |
| Venus Core Pool | Op_Bnb | 1,126 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,044（預かり） | 見た（12-24 借金 98,470 ドル） |
| SolidLizard Lending | Arbitrum | 1,013 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | Linea | 1,008 | 見た（12-25 作らない） |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 409,297,723 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,172,636 | 止めた単位だけ：cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,608,533 | fb_auction_comet_multi、fb_govexec_comet_multi |
| Compound V3 | Optimism | 1,906,000 | fb_auction_comet_multi、fb_govexec_comet_multi |
| Compound V3 | Polygon | 950,315 | fb_auction_comet_multi、fb_govexec_comet_multi |
| Compound V3 | Unichain | 56,891 | fb_govexec_comet_multi |
| Compound V3 | Mantle | 52,453（預かり） | 見た（12-24 同じく CHAINS に） |
| Compound V3 | Linea | 10,115 | fb_auction_comet_multi、fb_govexec_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,653,535,648 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Base | 1,514,569,548 | cx_base_morpho_profit_audit、fb_liq_morphopre_base、fb_morpho_hold_base |
| Morpho Blue | Robinhood Chain | 536,173,804 | fb_liq_morpho_robinhood、fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,290,207 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 108,259,295 | fb_liq_morpho_major_arb、fb_morpho_hold_arb、fb_liq_morpho_arb |
| Morpho Blue | Arc | 74,742,805 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 72,442,832 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,933,468 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 39,947,464 | 止めた単位だけ：fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,810,626 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,553,651 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,237,481 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,099,337 | fb_liq_morpho_katana、fb_liq_morpho_yv_katana |
| Morpho Blue | Etherlink | 3,321,242 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,873,946 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Citrea | 1,636,142 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 746,553 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,485 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 380,875 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,106 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,751 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,734 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,465 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,497 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,382,513 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,099,102 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,905,223 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,849,883 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,396,548 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_eth |
| Euler V2 | Base | 3,099,702 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 466,199 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,464 | fb_liq_euler_multi |
| Poppie | Binance | 190,524（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 175,245 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,271 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 109,633 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,231 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,512 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Sonic | 1,311,431（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,735 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 342,681 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Avalanche | 216,377 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 76,959 | 見た（12-25 作らない） |
| Silo V1 | Optimism | 16,749 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 106,319,138（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 48,407,586（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,613,079（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,808,294（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,542,550（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,081,194（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| POWERCITY Earn Protocol | Pulse | 810,100（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 762,690（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Sable Finance | Binance | 396,430（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| USDFC | Filecoin | 343,897（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 273,734（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 254,260（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Lybra V1 | Ethereum | 224,622（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Asymmetry USDaf | Ethereum | 216,434（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| PrismaLST | Ethereum | 197,741（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| xDollar | IoTeX | 170,465（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 167,889（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 156,386（預かり） | fb_redeem_spectra_pt_multi |
| Ethos Reserve | Optimism | 142,532（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 136,334（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| PolyQuity | Polygon | 89,605（預かり） | 止めた単位だけ：fb_redeem_jarvis_poly |
| Quill Finance | Scroll | 68,731（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 44,866（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,937（預かり） | fb_redeem_base_6b29、cx_base_eurc_flash_settlement、cx_base_eurc_peer_cycles |
| Fluid Protocol | Fuel | 33,311（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 28,610（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Fluity | Binance | 23,618（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| Preon Finance | Polygon | 20,822（預かり） | 止めた単位だけ：fb_redeem_jarvis_poly |
| Meridian Finance | Telos | 18,116（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,431（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,396（預かり） | fb_redeem_base_6b29、fb_redeem_spectra_pt_multi |
| Raft | Ethereum | 13,418（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| MahaDAO Arth | Ethereum | 12,756（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| TopShelf | Binance | 11,743（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| xDollar | Ethereum | 10,723（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Teddy Cash | Avalanche | 9,513（預かり） | fb_redeem_spectra_pt_multi |
| Vesta Finance | Arbitrum | 7,922（預かり） | fb_redeem_spectra_pt_multi |
| xDollar | Arbitrum | 5,095（預かり） | fb_redeem_spectra_pt_multi |
| Gravita Protocol | Optimism | 4,239（預かり） | 見た（12-24 WETH 1 個） |
| Money Protocol | RSK | 3,971（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,965（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,264（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| xDollar | Polygon | 2,615（預かり） | 止めた単位だけ：fb_redeem_jarvis_poly |
| Aurelius | Mantle | 2,526 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,218（預かり） | fb_redeem_spectra_pt_multi |
| TopShelf | Avalanche | 1,403（預かり） | fb_redeem_spectra_pt_multi |
| DeFi Dollar | Ethereum | 1,167（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 84,003,518 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,283,960 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,545,824 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,798 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 363,821,893 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,766,607 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,971,272 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 10,017,512 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 944,451 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,279,540（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,834,639（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,466,653（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,692,097（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,677,486（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,301,873（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,173,195（預かり） | keeper_paper_beefy_poly |
| Beefy | Avalanche | 1,642,839（預かり） | keeper_paper_beefy_avax |
| Beefy | Optimism | 1,639,314（預かり） | keeper_paper_beefy_op |
| Beefy | Robinhood Chain | 1,026,670（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 962,359（預かり） | 見た（12-25 作らない） |
| Beefy | Hyperliquid L1 | 542,105（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 110,671（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 92,981（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,057（預かり） | 見た（12-25 作らない） |
| Beefy | Linea | 44,698（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,696（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,898（預かり） | 見た（12-25 型が違う） |
| Beefy | Sei | 15,176（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,501（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,294（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,967（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,448（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,208（預かり） | 見た（12-25 作らない） |
| Magik Farm | Avalanche | 1,065（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 307,939,863（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,794,747（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,671,373（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 706,163（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 187,370（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 146,605（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 123,015（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 35,029（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,073（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,076（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,881,716（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,553（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,412,668（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,312,609（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,628,921（預かり） | 止めた単位だけ：fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | 見た（12-25 作らない） |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,243,065（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 98,245（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 73,125（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,655,294（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 671,556（預かり） | fb_auction_hai_op |
| H2Odata | Ethereum | 6,177（預かり） | 見た（12-25 作らない） |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,693,628（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 197,397（預かり） | 見た（12-24 作らない） |
| Arcadia V2 | Robinhood Chain | 154,753（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,860,821（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 489,890（預かり） | fb_keeper_mento_cdp_celo |

