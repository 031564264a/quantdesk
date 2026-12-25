# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 376 行、うち単位が無くまだ見ていないのは **0 行**（見て作らないと決めた・保留は 125 行）。ほかに、止めた単位しか無い行が 19 行（止めた理由が今も正しいかを、大きい順に読み直す）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,682,042,514 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,654,995,401 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,395,883 | fb_liq_aave3_plasma |
| Aave V3 | Base | 280,477,076 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 259,467,300 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 170,002,844 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 136,287,607 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 92,100,369 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,524,886 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,589,461 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 42,161,255 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,369,926 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,834,023 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,920,515 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Hydration Lending | HydraDX | 14,432,039 | 見た（12-24 EVM に契約を置けるの） |
| Mystic Finance Lending | Flare | 14,382,414（預かり） | 見た（12-25 Flare は単位あり） |
| RNT Lend | Polygon | 9,410,798 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,927,641 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,696,186 | fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4、fb_liq_aave_mantle |
| Mystic Finance Lending | Citrea | 5,131,188（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,288,530 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,155,262 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,811,947 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,852,521 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,814,430 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,042,621 | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,853 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 558,111 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 457,128 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,074 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 271,989 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| Solera | Plume Mainnet | 265,958（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,958（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,680 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,815（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,961（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,464 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 95,868（預かり） | 見た（12-25 作らない） |
| HyperYield | Hyperliquid L1 | 66,590 | 見た（12-25 作らない） |
| Aave V3 | zkSync Era | 57,769 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,189 | 見た（12-25 保留） |
| Kaskad | Robinhood Chain | 54,931 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 50,535 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| dTRINITY dLEND | Ethereum | 47,957（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Kaskad | Igra | 47,154 | fb_liq_aavefork_kaskad_igra |
| Avalon Finance | Klaytn | 46,376 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 44,122 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| Extra Finance Xlend | Optimism | 37,780 | live:liq_flash_l2_aave3_op |
| Amply Finance | Cronos zkEVM | 37,637 | 見た（12-25 単位あり） |
| Seamless V2 | Base | 35,503 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Manta | 35,171（預かり） | 止めた単位だけ：fb_liq_aavefork_manta_2f9b |
| Avalon Finance | Merlin | 26,868（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Avalon Finance | Bitlayer | 23,851 | 見た（12-24 Pool 0xea5c9） |
| Superlend | Etherlink | 23,628（預かり） | 止めた単位だけ：fb_liq_aavefork_superlend_etherlink |
| Aave V3 | Metis | 19,831 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,678 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,111（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,463 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,561 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,758 | 見た（12-25 作らない） |
| YLDR | Polygon | 8,726 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,219（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,985 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 4,994 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,656 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,598 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,228 | fb_liq_aave3_copy_pls |
| Zona | Robinhood Chain | 3,884 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,597 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,436（預かり） | 見た（12-24 Pool 0xdb7e0） |
| Glyph | Fraxtal | 2,342 | 見た（12-24 Aave v2 型） |
| ZeroLend Lending | Linea | 1,786（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,785 | fb_liq_aave3_multi、live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,393 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,175 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,054（預かり） | 見た（12-25 作らない） |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 12,765,878 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,587,574 | fb_liq_aave2_curve_poly、live:liq_flash_l2_aave3_poly、fb_liq_aave2_loop_poly |
| Aave V2 | Avalanche | 1,255,953 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 736,229 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 378,832 | fb_liq_aave2_radiant_base |
| KlayBank | Klaytn | 225,193 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 193,615 | fb_liq_aavefork_bsc_cb06 |
| Granary Finance | Ethereum | 117,772 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Starlay Finance | Astar | 116,630（預かり） | 見た（12-24 fb_liq_starl） |
| Radiant V2 | Arbitrum | 75,414 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 74,649 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V1 | Arbitrum | 70,428 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,299 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,864 | 見た（12-25 作らない） |
| Radiant V2 | Base | 42,738 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,835 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 33,754 | 止めた単位だけ：fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| UwU Lend | Ethereum | 29,996 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Lucky Peaches | Hemi | 23,790 | 見た（12-25 作らない） |
| Granary Finance | Metis | 19,839 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,218 | 見た（12-24 作らない） |
| Molend | Mode | 16,075 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,265 | 見た（12-25 作らない） |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,839 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,341 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,147 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,087（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,917 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,771 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,526 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,453 | 止めた単位だけ：fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,343 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,202 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,740 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |

## Compound v2 型の清算（103 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 191,657,826 | 止めた単位だけ：ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,995,749 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,999,285 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,699,309 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,437,898 | fb_liq_moonwell_base、fb_liq_moonwell_split_base、cx_base_moonwell_repeat_window |
| Kinetic | Flare | 5,805,870 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,851,934 | 止めた単位だけ：fb_hold_comp2_sei |
| Drops | Ethereum | 1,333,626 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,135,327 | fb_liq_capyfi_eth |
| LayerBank | Robinhood Chain | 1,095,555 | fb_liq_layerbank_robinhood |
| LayerBank | RSK | 1,061,932 | fb_liq_layerbank_rsk |
| Moonwell Lending | Ethereum | 873,990 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 790,937（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 589,473（預かり） | 見た（12-25 貸し借りではない） |
| Venus Core Pool | Ethereum | 564,054 | fb_liq_venus_eth |
| Venus Core Pool | zkSync Era | 548,280 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 487,904 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Iron Bank | Avalanche | 424,481 | 見た（12-25 fb_redeem_sp） |
| Fungify | Ethereum | 360,983 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 304,244 | fb_liq_venus_arb |
| Segment Finance | Binance | 302,618 | 見た（12-25 作らない） |
| Mendi Finance | Linea | 202,227 | fb_liq_mendi_linea |
| FilDA | Elastos | 182,144 | fb_liq_comp2_filda_esc |
| Aurigami | Aurora | 176,253 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 154,866（預かり） | 見た（12-25 貸し借りではない） |
| ZebraDAO | Base | 144,179 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 137,998 | fb_liq_moonwell_op |
| Basic | IoTeX | 123,137 | fb_liq_comp2_basic_iotex |
| Yam Finance | Ethereum | 107,232（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 99,127 | fb_liq_comp2_segment_bob |
| CREAM Lending | Binance | 78,145（預かり） | 見た（12-24 全 47 市場で担保の割） |
| ReactorFusion | zkSync Era | 73,850 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 66,063（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 64,287（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 60,802 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 60,707（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 52,910（預かり） | 止めた単位だけ：ds_arb_paper_ethereum |
| wefi | Boba | 51,879 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,428 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| wefi | Polygon | 41,041 | fb_liq_comp2_old_poly |
| Keom Protocol | Polygon | 37,121 | fb_liq_comp2_old_poly |
| Tectonic | Cronos | 36,894 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,333（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | XDC | 28,480 | 見た（12-25 作らない） |
| MachFi | Sonic | 28,117 | 見た（12-24 作らない） |
| Bastion | Aurora | 28,014 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,372（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,647 | 見た（12-24 全 10 市場が値段なし） |
| Sorta Finance | Arbitrum | 22,931 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Hundred Finance | Fantom | 20,396（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 20,086 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,342（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 18,389（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,388 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,943 | 見た（12-24 全 8 市場で） |
| WanLend | Wanchain | 15,825 | fb_liq_comp2_wanlend_wan |
| Aquarius Loan | Arbitrum | 15,521（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Demeter | Binance | 15,290 | 見た（12-24 借金 14,930 ドル） |
| WePiggy | Optimism | 13,769 | 見た（12-25 作らない） |
| WePiggy | Oasis | 13,301 | 見た（12-24 担保の割合が全部 0） |
| Peridot | Binance | 13,015 | 見た（12-24 借金 11,665 ドル） |
| Vee Finance | Avalanche | 12,764（預かり） | 見た（12-25 作らない） |
| Hover | Kava | 12,599 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,838 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 11,330 | 見た（12-25 作らない） |
| Capyfi | Base | 10,429 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Cozy V1 | Ethereum | 10,413 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,960 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| FilDA | IoTeX | 9,619 | fb_liq_comp2_basic_iotex |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、fb_liq_sumer_arb |
| fMoney | Sonic | 8,998 | 見た（12-24 0xd41e9fa6ec） |
| Iron Bank | Fantom | 8,789（預かり） | 見た（12-24 作らない） |
| Qubit | Binance | 7,800（預かり） | 見た（12-25 作らない） |
| WePiggy | Arbitrum | 7,782 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| LendeXe Finance | Ethereum | 7,775 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Sonne Finance | Base | 7,533 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Loanshark Core | Scroll | 6,895 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,858（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,805 | 見た（12-24 0x69a31e3d36） |
| Mesher | Klaytn | 5,489（預かり） | 見た（12-25 作らない） |
| Segment Finance | Op_Bnb | 5,256 | 見た（12-24 全 5 市場が値段なし） |
| Agora | Metis | 5,044（預かり） | 見た（12-24 作らない） |
| WePiggy | Ethereum | 4,711 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Lodestar V1 | Arbitrum | 4,435 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| FilDA | Bittorrent | 4,371 | fb_liq_comp2_filda_btt |
| MetaLend | Ronin | 3,511 | 見た（12-24 借金 2 ドル・担保の割） |
| Tropykus RSK | RSK | 2,991 | 見た（12-24 中の値段では借金 386） |
| Qubit | Klaytn | 2,981（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Sumer.money | Berachain | 2,974 | fb_liq_sumer_bera |
| Hundred Finance | Polygon | 2,361（預かり） | fb_liq_comp2_old_poly |
| ENZO Finance | Bitlayer | 2,288 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,158 | fb_liq_comp2_old_poly |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,530 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,442 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| CREAM Lending | Arbitrum | 1,434 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Sumer.money | CORE | 1,336 | 見た（12-25 作らない） |
| Shoebill V2 | zkLink | 1,318 | 見た（12-25 作らない） |
| Venus Core Pool | Op_Bnb | 1,129 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,056（預かり） | 見た（12-24 借金 98,470 ドル） |
| SolidLizard Lending | Arbitrum | 1,011 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | Linea | 1,008 | 見た（12-25 作らない） |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 410,062,763 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,187,320 | 止めた単位だけ：cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,625,725 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,917,547 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,372 | fb_auction_comet_multi |
| Compound V3 | Unichain | 57,078 | 見た（12-24 fb_auction_c） |
| Compound V3 | Mantle | 52,453（預かり） | 見た（12-24 同じく CHAINS に） |
| Compound V3 | Linea | 10,115 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,657,348,807 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Base | 1,514,482,658 | cx_base_morpho_profit_audit、fb_liq_morphopre_base、fb_morpho_hold_base |
| Morpho Blue | Robinhood Chain | 535,943,660 | fb_liq_morpho_robinhood、fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,286,309 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 108,259,765 | fb_liq_morpho_major_arb、fb_morpho_hold_arb、fb_liq_morpho_arb |
| Morpho Blue | Arc | 74,736,771 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 72,367,625 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 70,301,436 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 39,943,299 | 止めた単位だけ：fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,790,281 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,548,352 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,225,818 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,105,078 | fb_liq_morpho_katana、fb_liq_morpho_yv_katana |
| Morpho Blue | Etherlink | 3,321,132 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,895,515 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Citrea | 1,634,596 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 751,492 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,307 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 384,844 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,106 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,753 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,731 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,465 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,505 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,533,359 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,105,874 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,800,867 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,851,207 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,412,969 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_eth |
| Euler V2 | Base | 3,149,080 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 470,898 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,462 | fb_liq_euler_multi |
| Poppie | Binance | 190,674（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 175,142 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,286 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 110,656 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,261 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,486 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Sonic | 1,312,067（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,727 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 347,357 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Avalanche | 216,469 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 78,542 | 見た（12-25 作らない） |
| Silo V1 | Optimism | 16,832 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 107,631,801（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 49,223,615（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,652,579（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,838,512（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,575,711（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,097,672（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| POWERCITY Earn Protocol | Pulse | 813,724（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 765,453（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Sable Finance | Binance | 398,487（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| USDFC | Filecoin | 347,340（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 287,136（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 257,424（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Lybra V1 | Ethereum | 228,535（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Asymmetry USDaf | Ethereum | 216,772（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| PrismaLST | Ethereum | 197,778（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| xDollar | IoTeX | 170,465（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 167,889（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 156,386（預かり） | fb_redeem_spectra_pt_multi |
| Ethos Reserve | Optimism | 142,532（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 134,671（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| PolyQuity | Polygon | 89,575（預かり） | 見た（12-24 WMATIC の市場） |
| Quill Finance | Scroll | 68,731（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 44,866（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,497（預かり） | fb_redeem_base_6b29、cx_base_eurc_flash_settlement、cx_base_eurc_peer_cycles |
| Fluid Protocol | Fuel | 33,311（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 28,610（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Fluity | Binance | 23,444（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| Preon Finance | Polygon | 20,822（預かり） | 見た（12-24 TroveManager） |
| Meridian Finance | Telos | 18,018（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,489（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,278（預かり） | fb_redeem_base_6b29、fb_redeem_spectra_pt_multi |
| Raft | Ethereum | 13,418（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| MahaDAO Arth | Ethereum | 12,823（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| TopShelf | Binance | 11,603（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| xDollar | Ethereum | 10,723（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| Teddy Cash | Avalanche | 9,513（預かり） | fb_redeem_spectra_pt_multi |
| Vesta Finance | Arbitrum | 7,803（預かり） | fb_redeem_spectra_pt_multi |
| xDollar | Arbitrum | 5,095（預かり） | fb_redeem_spectra_pt_multi |
| Gravita Protocol | Optimism | 4,318（預かり） | 見た（12-24 WETH 1 個） |
| Money Protocol | RSK | 3,994（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,968（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,260（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |
| xDollar | Polygon | 2,615（預かり） | 見た（12-24 Trove 1 個） |
| Aurelius | Mantle | 2,526 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,218（預かり） | fb_redeem_spectra_pt_multi |
| TopShelf | Avalanche | 1,392（預かり） | fb_redeem_spectra_pt_multi |
| DeFi Dollar | Ethereum | 1,167（預かり） | fb_redeem_etherfi_eth、fb_redeem_fxb_eth、fb_redeem_reth_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,994,349 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,355,760 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,546,281 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,834 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 364,418,134 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,822,881 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,973,230 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 10,067,647 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 947,977 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,447,377（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,899,376（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,499,176（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,736,630（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,683,434（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,309,444（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,182,753（預かり） | keeper_paper_beefy_poly |
| Beefy | Avalanche | 1,652,269（預かり） | keeper_paper_beefy_avax |
| Beefy | Optimism | 1,648,349（預かり） | keeper_paper_beefy_op |
| Beefy | Robinhood Chain | 1,029,279（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 962,617（預かり） | 見た（12-25 作らない） |
| Beefy | Hyperliquid L1 | 543,670（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 110,612（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 93,009（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,812（預かり） | 見た（12-25 作らない） |
| Beefy | Linea | 45,124（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,837（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 35,032（預かり） | 見た（12-25 型が違う） |
| Beefy | Sei | 15,381（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,628（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,471（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 8,037（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,449（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,256（預かり） | 見た（12-25 作らない） |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 308,499,655（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Equilibria | Ethereum | 4,807,254（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,790,542（預かり） | 見た（12-25 作らない） |
| Convex Finance | Arbitrum | 710,502（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 186,478（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 146,498（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 122,869（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 35,198（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,073（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,076（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,862,247（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,567（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,488,235（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,386,310（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,635,821（預かり） | 止めた単位だけ：fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | 見た（12-25 作らない） |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,344,893（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 101,756（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 76,584（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,675,731（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 683,690（預かり） | fb_auction_hai_op |
| H2Odata | Ethereum | 6,060（預かり） | 見た（12-25 作らない） |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,696,162（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 195,755（預かり） | 見た（12-24 作らない） |
| Arcadia V2 | Robinhood Chain | 154,220（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,866,364（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 490,679（預かり） | fb_keeper_mento_cdp_celo |

