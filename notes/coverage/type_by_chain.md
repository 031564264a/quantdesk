# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **0 行**（見て作らないと決めた・保留は 127 行）。ほかに、止めた単位しか無い行が 19 行（止めた理由が今も正しいかを、大きい順に読み直す）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,581,103,737 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,622,748,227 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,246,830 | fb_liq_aave3_plasma |
| Aave V3 | Base | 277,710,561 | live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 256,143,036 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,933,145 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 136,400,948 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,594,127 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,493,009 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,346,160 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,752,735 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,192,127 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,534,965 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,918,654 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,326,523（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,219,837 | 見た（12-24 EVM に契約を置けるの） |
| RNT Lend | Polygon | 9,410,295 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,912,016 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,686,952 | fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4、fb_liq_aave_mantle |
| Mystic Finance Lending | Citrea | 4,959,703（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,284,937 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,076,961 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,748,168 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,851,908 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,826,822 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,038,025 | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,791 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 555,369 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,302 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,103 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 282,487 | live:liq_flash_l2_aave3_base |
| Solera | Plume Mainnet | 265,908（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,908（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,058 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,582（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,779（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,370 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 98,014（預かり） | 見た（12-25 作らない） |
| HyperYield | Hyperliquid L1 | 66,307 | 見た（12-25 作らない） |
| Aave V3 | zkSync Era | 57,568 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,188 | 見た（12-25 保留） |
| Kaskad | Robinhood Chain | 54,526 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 49,669 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 48,077 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 46,688（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 45,853 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 43,660 | live:liq_flash_l2_aave3_base |
| Amply Finance | Cronos zkEVM | 37,567 | 見た（12-25 単位あり） |
| Extra Finance Xlend | Optimism | 37,012 | live:liq_flash_l2_aave3_op |
| ZeroLend Lending | Manta | 35,145（預かり） | 止めた単位だけ：fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,634 | live:liq_flash_l2_aave3_base |
| Avalon Finance | Merlin | 30,009（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Superlend | Etherlink | 29,423（預かり） | 止めた単位だけ：fb_liq_aavefork_superlend_etherlink |
| Avalon Finance | Bitlayer | 23,441 | 見た（12-24 Pool 0xea5c9） |
| Aave V3 | Metis | 19,811 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,509 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,067（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,283 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,533 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,717 | 見た（12-25 作らない） |
| YLDR | Polygon | 8,652 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,146（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,894 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 4,988 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,639 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,459 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,188 | 見た（12-24 清算は許可制） |
| Zona | Robinhood Chain | 3,885 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,579 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,432（預かり） | 見た（12-24 Pool 0xdb7e0） |
| Glyph | Fraxtal | 2,267 | 見た（12-24 Aave v2 型） |
| ZeroLend Lending | Linea | 1,774（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,761 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,367 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,161 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,043（預かり） | 見た（12-25 作らない） |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 12,623,040 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,584,647 | fb_liq_aave2_curve_poly、live:liq_flash_l2_aave3_poly、fb_liq_aave2_loop_poly |
| Aave V2 | Avalanche | 1,253,997 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 734,340 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 373,992 | fb_liq_aave2_radiant_base |
| KlayBank | Klaytn | 224,024 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 187,414 | fb_liq_aavefork_bsc_cb06 |
| Starlay Finance | Astar | 116,629（預かり） | 見た（12-24 fb_liq_starl） |
| Granary Finance | Ethereum | 116,281 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V2 | Arbitrum | 74,707 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 72,962 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V1 | Arbitrum | 70,372 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,427 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,714 | 見た（12-25 作らない） |
| Radiant V2 | Base | 42,406 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,045 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 32,943 | 止めた単位だけ：fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| UwU Lend | Ethereum | 29,969 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Lucky Peaches | Hemi | 23,777 | 見た（12-25 作らない） |
| Granary Finance | Metis | 19,828 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,193 | 見た（12-24 作らない） |
| Molend | Mode | 15,863 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,259 | 見た（12-25 作らない） |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,835 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,287 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,144 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,075（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,881 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,752 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,473 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,440 | 止めた単位だけ：fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,313 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,197 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,705 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 190,447,039 | 止めた単位だけ：ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,995,746 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,798,390 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,685,837 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,343,936 | fb_liq_moonwell_base、fb_liq_moonwell_split_base、cx_base_moonwell_repeat_window |
| Kinetic | Flare | 5,750,681 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,832,202 | 止めた単位だけ：fb_hold_comp2_sei |
| Drops | Ethereum | 1,310,296 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_capyfi_eth |
| LayerBank | RSK | 1,061,979 | fb_liq_layerbank_rsk |
| LayerBank | Robinhood Chain | 902,152 | fb_liq_layerbank_robinhood |
| Moonwell Lending | Ethereum | 861,695 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 788,060（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 589,085（預かり） | 見た（12-25 貸し借りではない） |
| Venus Core Pool | Ethereum | 559,044 | fb_liq_venus_eth |
| Venus Core Pool | zkSync Era | 538,580 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 482,201 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Iron Bank | Avalanche | 423,108 | 見た（12-25 fb_redeem_sp） |
| Fungify | Ethereum | 359,011 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 303,325 | fb_liq_venus_arb |
| Segment Finance | Binance | 294,825 | 見た（12-25 作らない） |
| Capyfi | LaChain Network | 223,752 | 見た（12-25 保留） |
| Mendi Finance | Linea | 200,055 | fb_liq_mendi_linea |
| FilDA | Elastos | 184,882 | fb_liq_comp2_filda_esc |
| Aurigami | Aurora | 172,162 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 153,043（預かり） | 見た（12-25 貸し借りではない） |
| ZebraDAO | Base | 142,511 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 135,460 | fb_liq_moonwell_op |
| Basic | IoTeX | 116,594 | fb_liq_comp2_basic_iotex |
| Yam Finance | Ethereum | 107,002（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 98,168 | fb_liq_comp2_segment_bob |
| CREAM Lending | Binance | 77,435（預かり） | 見た（12-24 全 47 市場で担保の割） |
| ReactorFusion | zkSync Era | 73,126 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 65,276（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 63,260（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 60,534 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 59,629（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 52,945（預かり） | 止めた単位だけ：ds_arb_paper_ethereum |
| wefi | Boba | 51,877 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,407 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,830 | fb_liq_comp2_old_poly |
| Keom Protocol | Polygon | 36,978 | fb_liq_comp2_old_poly |
| Tectonic | Cronos | 36,886 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,267（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | XDC | 28,542 | 見た（12-25 作らない） |
| MachFi | Sonic | 28,174 | 見た（12-24 作らない） |
| Bastion | Aurora | 27,792 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,277（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,509 | 見た（12-24 全 10 市場が値段なし） |
| Sorta Finance | Arbitrum | 22,830 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Hundred Finance | Fantom | 20,319（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 19,994 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,318（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 18,204（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,258 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,893 | 見た（12-24 全 8 市場で） |
| Aquarius Loan | Arbitrum | 15,347（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| WanLend | Wanchain | 15,265 | fb_liq_comp2_wanlend_wan |
| Demeter | Binance | 14,950 | 見た（12-24 借金 14,930 ドル） |
| WePiggy | Optimism | 13,731 | 見た（12-25 作らない） |
| WePiggy | Oasis | 13,297 | 見た（12-24 担保の割合が全部 0） |
| Peridot | Binance | 12,980 | 見た（12-24 借金 11,665 ドル） |
| Vee Finance | Avalanche | 12,737（預かり） | 見た（12-25 作らない） |
| Hover | Kava | 12,596 | 見た（12-24 作らない） |
| FilDA | IoTeX | 12,595 | fb_liq_comp2_basic_iotex |
| Capyfi | World Chain | 11,869 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 11,101 | 見た（12-25 作らない） |
| Capyfi | Base | 10,320 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Cozy V1 | Ethereum | 10,307 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,949 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、fb_liq_sumer_arb |
| fMoney | Sonic | 8,700 | 見た（12-24 0xd41e9fa6ec） |
| Iron Bank | Fantom | 8,574（預かり） | 見た（12-24 作らない） |
| WePiggy | Arbitrum | 7,777 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Qubit | Binance | 7,708（預かり） | 見た（12-25 作らない） |
| LendeXe Finance | Ethereum | 7,708 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Sonne Finance | Base | 7,516 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Loanshark Core | Scroll | 6,861 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,859（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,800 | 見た（12-24 0x69a31e3d36） |
| Mesher | Klaytn | 5,482（預かり） | 見た（12-25 作らない） |
| Agora | Metis | 5,060（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,905 | 見た（12-24 全 5 市場が値段なし） |
| WePiggy | Ethereum | 4,660 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| FilDA | Bittorrent | 4,371 | fb_liq_comp2_filda_btt |
| Lodestar V1 | Arbitrum | 4,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| MetaLend | Ronin | 3,507 | 見た（12-24 借金 2 ドル・担保の割） |
| Sumer.money | Berachain | 2,974 | fb_liq_sumer_bera |
| Tropykus RSK | RSK | 2,969 | 見た（12-24 中の値段では借金 386） |
| Qubit | Klaytn | 2,956（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Hundred Finance | Polygon | 2,359（預かり） | fb_liq_comp2_old_poly |
| ENZO Finance | Bitlayer | 2,281 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,151 | fb_liq_comp2_old_poly |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,553 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,439 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| CREAM Lending | Arbitrum | 1,433 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Sumer.money | CORE | 1,336 | 見た（12-25 作らない） |
| Shoebill V2 | zkLink | 1,285 | 見た（12-25 作らない） |
| Venus Core Pool | Op_Bnb | 1,125 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,034（預かり） | 見た（12-24 借金 98,470 ドル） |
| SolidLizard Lending | Arbitrum | 1,010 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | Linea | 1,008 | 見た（12-25 作らない） |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 406,403,063 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,160,705 | 止めた単位だけ：cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,594,289 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,895,617 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,299 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,735 | 見た（12-24 fb_auction_c） |
| Compound V3 | Mantle | 52,445（預かり） | 見た（12-24 同じく CHAINS に） |
| Compound V3 | Linea | 10,114 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,663,374,667 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Base | 1,511,963,188 | cx_base_morpho_profit_audit、fb_liq_morphopre_base、fb_morpho_hold_base |
| Morpho Blue | Robinhood Chain | 535,596,485 | fb_liq_morpho_robinhood、fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,283,974 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 107,616,130 | fb_liq_morpho_major_arb、fb_morpho_hold_arb、fb_liq_morpho_arb |
| Morpho Blue | Arc | 74,725,944 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 72,138,392 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,852,673 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,108,032 | 止めた単位だけ：fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,862,530 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,220,893 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,178,867 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,103,641 | fb_liq_morpho_katana、fb_liq_morpho_yv_katana |
| Morpho Blue | Etherlink | 3,321,132 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,808,288 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Citrea | 1,591,950 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 739,340 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,231 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 374,707 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,104 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,761 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,731 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,465 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,497 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,209,929 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,094,327 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,698,584 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,848,720 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,382,900 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_eth |
| Euler V2 | Base | 3,072,363 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 459,147 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,406 | fb_liq_euler_multi |
| Poppie | Binance | 190,721（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 174,695 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,239 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 108,045 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,257 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,491 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Sonic | 1,298,638（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,735 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 340,613 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Avalanche | 216,340 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 74,997 | 見た（12-25 作らない） |
| Silo V1 | Optimism | 16,349 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 104,993,872（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 47,861,410（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,767,901（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,780,538（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,577,849（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,074,996（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| POWERCITY Earn Protocol | Pulse | 811,559（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 760,576（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Sable Finance | Binance | 392,964（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| USDFC | Filecoin | 338,837（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 283,566（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 251,166（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Lybra V1 | Ethereum | 222,381（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Asymmetry USDaf | Ethereum | 216,730（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| PrismaLST | Ethereum | 194,427（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| xDollar | IoTeX | 174,147（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 168,707（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 152,549（預かり） | fb_redeem_spectra_pt_multi |
| Ethos Reserve | Optimism | 139,063（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 132,807（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| PolyQuity | Polygon | 89,552（預かり） | 見た（12-24 WMATIC の市場） |
| Quill Finance | Scroll | 66,359（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 43,316（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,084（預かり） | fb_redeem_base_6b29、cx_base_eurc_flash_settlement、cx_base_eurc_peer_cycles |
| Fluid Protocol | Fuel | 32,315（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,554（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Fluity | Binance | 23,156（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| Preon Finance | Polygon | 20,806（預かり） | 見た（12-24 TroveManager） |
| Meridian Finance | Telos | 18,391（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,358（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,199（預かり） | fb_redeem_base_6b29、fb_redeem_spectra_pt_multi |
| Raft | Ethereum | 12,977（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| MahaDAO Arth | Ethereum | 12,559（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| TopShelf | Binance | 11,531（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| xDollar | Ethereum | 10,502（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Teddy Cash | Avalanche | 9,279（預かり） | fb_redeem_spectra_pt_multi |
| Vesta Finance | Arbitrum | 7,764（預かり） | fb_redeem_spectra_pt_multi |
| xDollar | Arbitrum | 4,947（預かり） | fb_redeem_spectra_pt_multi |
| Gravita Protocol | Optimism | 4,177（預かり） | 見た（12-24 WETH 1 個） |
| Money Protocol | RSK | 3,941（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,882（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,197（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| xDollar | Polygon | 2,590（預かり） | 見た（12-24 Trove 1 個） |
| Aurelius | Mantle | 2,473 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,201（預かり） | fb_redeem_spectra_pt_multi |
| TopShelf | Avalanche | 1,394（預かり） | fb_redeem_spectra_pt_multi |
| DeFi Dollar | Ethereum | 1,155（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,944,653 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,299,122 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,545,233 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,770 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 360,884,836 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,401,481 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,970,240 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 9,984,156 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 941,591 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,103,999（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,801,625（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,434,555（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,667,116（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,662,717（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,301,121（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,091,011（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,635,630（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,629,794（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,022,158（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 962,603（預かり） | 見た（12-25 作らない） |
| Beefy | Hyperliquid L1 | 543,106（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 109,946（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 92,935（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 50,812（預かり） | 見た（12-25 作らない） |
| Beefy | Linea | 44,352（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 39,664（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 35,039（預かり） | 見た（12-25 型が違う） |
| Beefy | Sei | 15,073（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,596（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,269（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,906（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,392（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,185（預かり） | 見た（12-25 作らない） |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 303,603,410（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,779,288（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,632,484（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 702,087（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 184,186（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 143,327（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 104,986（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 34,856（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,053（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,075（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,719,590（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,543（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,334,529（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,317,466（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,615,191（預かり） | 止めた単位だけ：fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | 見た（12-25 作らない） |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,141,561（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 96,185（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 71,809（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,633,740（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 661,543（預かり） | fb_auction_hai_op |
| H2Odata | Ethereum | 6,042（預かり） | 見た（12-25 作らない） |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,687,617（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 194,420（預かり） | 見た（12-24 作らない） |
| Arcadia V2 | Robinhood Chain | 153,834（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,861,655（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 489,950（預かり） | fb_keeper_mento_cdp_celo |

