# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **0 行**（見て作らないと決めた・保留は 126 行）。ほかに、止めた単位しか無い行が 19 行（止めた理由が今も正しいかを、大きい順に読み直す）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,592,899,921 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,621,173,757 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,388,048 | fb_liq_aave3_plasma |
| Aave V3 | Base | 277,936,318 | live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 256,642,072 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,932,684 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 136,809,352 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,676,627 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,448,287 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,394,961 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,934,785 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,311,628 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,577,471 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,919,596 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,354,879（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,233,830 | 見た（12-24 EVM に契約を置けるの） |
| RNT Lend | Polygon | 9,411,745 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,914,804 | fb_liq_aave3_gnosis、fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,686,393 | fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4、fb_liq_aave_mantle |
| Mystic Finance Lending | Citrea | 5,168,109（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,268,302 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,082,686 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,756,949 | fb_liq_aave3_linea |
| HypurrFi Pooled | Hyperliquid L1 | 1,827,793 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | MegaETH | 1,824,034 | fb_liq_aave3_megaeth |
| Aave V3 | Sonic | 1,037,055 | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,825 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 556,241 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Aave V3 | Celo | 456,124 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,081 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 320,072 | live:liq_flash_l2_aave3_base |
| Solera | Plume Mainnet | 265,920（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,920（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,108 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,800（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,796（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,416 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 94,433（預かり） | 見た（12-25 作らない） |
| HyperYield | Hyperliquid L1 | 66,645 | 見た（12-25 作らない） |
| Aave V3 | zkSync Era | 57,602 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,188 | 見た（12-25 保留） |
| Kaskad | Robinhood Chain | 54,572 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 49,903 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 48,112 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 46,943（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 46,003 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 43,687 | live:liq_flash_l2_aave3_base |
| Amply Finance | Cronos zkEVM | 37,624 | 見た（12-25 単位あり） |
| Extra Finance Xlend | Optimism | 37,116 | live:liq_flash_l2_aave3_op |
| ZeroLend Lending | Manta | 35,123（預かり） | 止めた単位だけ：fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,750 | live:liq_flash_l2_aave3_base |
| Superlend | Etherlink | 29,366（預かり） | 止めた単位だけ：fb_liq_aavefork_superlend_etherlink |
| Avalon Finance | Merlin | 26,615（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Avalon Finance | Bitlayer | 23,492 | 見た（12-24 Pool 0xea5c9） |
| Aave V3 | Metis | 19,818 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,522 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,073（預かり） | fb_liq_aave3_sonic、ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,390 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,543 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,710 | 見た（12-25 作らない） |
| YLDR | Polygon | 8,655 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,173（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,917 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 4,994 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,647 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,496 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,229 | fb_liq_aave3_copy_pls |
| Zona | Robinhood Chain | 3,884 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,581 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,435（預かり） | 見た（12-24 Pool 0xdb7e0） |
| Glyph | Fraxtal | 2,283 | 見た（12-24 Aave v2 型） |
| ZeroLend Lending | Linea | 1,779（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,766 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,371 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,162 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,045（預かり） | 見た（12-25 作らない） |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,783,002 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,585,273 | fb_liq_aave2_curve_poly、live:liq_flash_l2_aave3_poly、fb_liq_aave2_loop_poly |
| Aave V2 | Avalanche | 1,254,522 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 734,520 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 374,493 | fb_liq_aave2_radiant_base |
| KlayBank | Klaytn | 225,059 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 189,521 | fb_liq_aavefork_bsc_cb06 |
| Starlay Finance | Astar | 116,640（預かり） | 見た（12-24 fb_liq_starl） |
| Granary Finance | Ethereum | 116,483 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V2 | Arbitrum | 74,802 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 73,171 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V1 | Arbitrum | 70,389 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,206 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,757 | 見た（12-25 作らない） |
| Radiant V2 | Base | 42,427 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,257 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 33,407 | 止めた単位だけ：fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,914 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| UwU Lend | Ethereum | 29,986 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Lucky Peaches | Hemi | 23,787 | 見た（12-25 作らない） |
| Granary Finance | Metis | 19,825 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,200 | 見た（12-24 作らない） |
| Molend | Mode | 15,922 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,264 | 見た（12-25 作らない） |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,836 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,301 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,145 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,081（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,895 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,754 | 止めた単位だけ：fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,496 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,444 | 止めた単位だけ：fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,301 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,199 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,713 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 190,723,320 | 止めた単位だけ：ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,997,071 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,829,206 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,690,412 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,347,978 | fb_liq_moonwell_base、fb_liq_moonwell_split_base、cx_base_moonwell_repeat_window |
| Kinetic | Flare | 5,769,931 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,834,208 | 止めた単位だけ：fb_hold_comp2_sei |
| Drops | Ethereum | 1,317,159 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_capyfi_eth |
| LayerBank | RSK | 1,062,240 | fb_liq_layerbank_rsk |
| LayerBank | Robinhood Chain | 1,029,391 | fb_liq_layerbank_robinhood |
| Moonwell Lending | Ethereum | 863,436 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 788,058（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 588,759（預かり） | 見た（12-25 貸し借りではない） |
| Venus Core Pool | Ethereum | 559,680 | fb_liq_venus_eth |
| Venus Core Pool | zkSync Era | 539,873 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 483,077 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Iron Bank | Avalanche | 423,707 | 見た（12-25 fb_redeem_sp） |
| Fungify | Ethereum | 359,871 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 303,454 | fb_liq_venus_arb |
| Segment Finance | Binance | 295,864 | 見た（12-25 作らない） |
| Capyfi | LaChain Network | 223,752 | 見た（12-25 保留） |
| Mendi Finance | Linea | 200,329 | fb_liq_mendi_linea |
| FilDA | Elastos | 184,771 | fb_liq_comp2_filda_esc |
| Aurigami | Aurora | 172,677 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 153,546（預かり） | 見た（12-25 貸し借りではない） |
| ZebraDAO | Base | 143,145 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 135,772 | fb_liq_moonwell_op |
| Basic | IoTeX | 123,887 | fb_liq_comp2_basic_iotex |
| Yam Finance | Ethereum | 107,063（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 98,267 | fb_liq_comp2_segment_bob |
| CREAM Lending | Binance | 77,553（預かり） | 見た（12-24 全 47 市場で担保の割） |
| ReactorFusion | zkSync Era | 73,218 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 65,478（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 63,696（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 61,361（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 60,688 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 52,950（預かり） | 止めた単位だけ：ds_arb_paper_ethereum |
| wefi | Boba | 51,879 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,413 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,898 | fb_liq_comp2_old_poly |
| Keom Protocol | Polygon | 37,015 | fb_liq_comp2_old_poly |
| Tectonic | Cronos | 36,870 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,259（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | XDC | 28,504 | 見た（12-25 作らない） |
| MachFi | Sonic | 28,143 | 見た（12-24 作らない） |
| Bastion | Aurora | 27,986 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,301（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,561 | 見た（12-24 全 10 市場が値段なし） |
| Sorta Finance | Arbitrum | 22,866 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Hundred Finance | Fantom | 20,327（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 20,020 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,342（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 18,489（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| WanLend | Wanchain | 16,887 | fb_liq_comp2_wanlend_wan |
| FilDA | IoTeX | 16,464 | fb_liq_comp2_basic_iotex |
| Torches | Kucoin | 16,295 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,908 | 見た（12-24 全 8 市場で） |
| Aquarius Loan | Arbitrum | 15,384（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Demeter | Binance | 15,091 | 見た（12-24 借金 14,930 ドル） |
| WePiggy | Optimism | 13,727 | 見た（12-25 作らない） |
| WePiggy | Oasis | 13,298 | 見た（12-24 担保の割合が全部 0） |
| Peridot | Binance | 12,985 | 見た（12-24 借金 11,665 ドル） |
| Vee Finance | Avalanche | 12,749（預かり） | 見た（12-25 作らない） |
| Hover | Kava | 12,597 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,869 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 11,150 | 見た（12-25 作らない） |
| Cozy V1 | Ethereum | 10,336 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Capyfi | Base | 10,320 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Venus Core Pool | Base | 9,951 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、fb_liq_sumer_arb |
| fMoney | Sonic | 8,805 | 見た（12-24 0xd41e9fa6ec） |
| Iron Bank | Fantom | 8,635（預かり） | 見た（12-24 作らない） |
| WePiggy | Arbitrum | 7,778 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| LendeXe Finance | Ethereum | 7,721 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Qubit | Binance | 7,710（預かり） | 見た（12-25 作らない） |
| Sonne Finance | Base | 7,520 | 止めた単位だけ：fb_liq_comp2_base_fd68 |
| Loanshark Core | Scroll | 6,874 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,857（預かり） | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,802 | 見た（12-24 0x69a31e3d36） |
| Mesher | Klaytn | 5,501（預かり） | 見た（12-25 作らない） |
| Agora | Metis | 5,044（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,917 | 見た（12-24 全 5 市場が値段なし） |
| WePiggy | Ethereum | 4,674 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| FilDA | Bittorrent | 4,368 | fb_liq_comp2_filda_btt |
| Lodestar V1 | Arbitrum | 4,343 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| MetaLend | Ronin | 3,508 | 見た（12-24 借金 2 ドル・担保の割） |
| Tropykus RSK | RSK | 2,977 | 見た（12-24 中の値段では借金 386） |
| Sumer.money | Berachain | 2,974 | fb_liq_sumer_bera |
| Qubit | Klaytn | 2,953（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Hundred Finance | Polygon | 2,360（預かり） | fb_liq_comp2_old_poly |
| ENZO Finance | Bitlayer | 2,280 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,154 | fb_liq_comp2_old_poly |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_main_eth、fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,545 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,439 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| CREAM Lending | Arbitrum | 1,433 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Sumer.money | CORE | 1,336 | 見た（12-25 作らない） |
| Shoebill V2 | zkLink | 1,290 | 見た（12-25 作らない） |
| Venus Core Pool | Op_Bnb | 1,125 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,041（預かり） | 見た（12-24 借金 98,470 ドル） |
| SolidLizard Lending | Arbitrum | 1,011 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | Linea | 1,008 | 見た（12-25 作らない） |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 406,792,440 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,165,193 | 止めた単位だけ：cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,600,117 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,896,879 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,342 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,782 | 見た（12-24 fb_auction_c） |
| Compound V3 | Mantle | 52,446（預かり） | 見た（12-24 同じく CHAINS に） |
| Compound V3 | Linea | 10,115 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,692,814,919 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Base | 1,512,688,872 | cx_base_morpho_profit_audit、fb_liq_morphopre_base、fb_morpho_hold_base |
| Morpho Blue | Robinhood Chain | 535,665,916 | fb_liq_morpho_robinhood、fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,284,552 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 108,251,297 | fb_liq_morpho_major_arb、fb_morpho_hold_arb、fb_liq_morpho_arb |
| Morpho Blue | Arc | 74,726,499 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 72,256,100 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,907,362 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,114,350 | 止めた単位だけ：fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,909,411 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,246,414 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,186,554 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,103,657 | fb_liq_morpho_katana、fb_liq_morpho_yv_katana |
| Morpho Blue | Etherlink | 3,321,373 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,855,682 | cx_eth_morpho_venue_split_scout、fb_liq_morpho_eth、fb_liq_morphopre_eth |
| Morpho Blue | Citrea | 1,618,950 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 742,584 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,283 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 377,306 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,105 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,756 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,731 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,464 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,494 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,289,167 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,098,970 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,749,633 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,849,681 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,387,536 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_eth |
| Euler V2 | Base | 3,112,228 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 462,011 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,430 | fb_liq_euler_multi |
| Poppie | Binance | 190,451（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 174,998 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,251 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 108,718 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,259 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,494 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Sonic | 1,301,699（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,731 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 342,040 | fb_liq_silo1_all_arb、fb_liq_silo2_arb、fb_liq_silo1_arb |
| Silo V2 | Avalanche | 216,379 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 78,307 | 見た（12-25 作らない） |
| Silo V1 | Optimism | 16,362 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 105,282,918（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 48,054,669（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,770,378（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,804,842（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,568,214（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,079,763（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| POWERCITY Earn Protocol | Pulse | 825,076（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 761,123（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Sable Finance | Binance | 395,622（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| USDFC | Filecoin | 340,020（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 288,820（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 251,744（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Lybra V1 | Ethereum | 222,977（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Asymmetry USDaf | Ethereum | 216,675（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| PrismaLST | Ethereum | 194,790（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| xDollar | IoTeX | 170,694（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 169,941（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 153,663（預かり） | fb_redeem_spectra_pt_multi |
| Ethos Reserve | Optimism | 140,888（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 133,216（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| PolyQuity | Polygon | 89,537（預かり） | 見た（12-24 WMATIC の市場） |
| Quill Finance | Scroll | 66,851（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 43,681（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,206（預かり） | fb_redeem_base_6b29、cx_base_eurc_flash_settlement、cx_base_eurc_peer_cycles |
| Fluid Protocol | Fuel | 32,657（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,980（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Fluity | Binance | 23,250（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| Preon Finance | Polygon | 20,822（預かり） | 見た（12-24 TroveManager） |
| Meridian Finance | Telos | 17,993（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,398（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,278（預かり） | fb_redeem_base_6b29、fb_redeem_spectra_pt_multi |
| Raft | Ethereum | 13,053（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| MahaDAO Arth | Ethereum | 12,592（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| TopShelf | Binance | 11,603（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi |
| xDollar | Ethereum | 10,562（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| Teddy Cash | Avalanche | 9,367（預かり） | fb_redeem_spectra_pt_multi |
| Vesta Finance | Arbitrum | 7,787（預かり） | fb_redeem_spectra_pt_multi |
| xDollar | Arbitrum | 4,975（預かり） | fb_redeem_spectra_pt_multi |
| Gravita Protocol | Optimism | 4,196（預かり） | 見た（12-24 WETH 1 個） |
| Money Protocol | RSK | 3,942（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,903（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,204（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |
| xDollar | Polygon | 2,594（預かり） | 見た（12-24 Trove 1 個） |
| Aurelius | Mantle | 2,496 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,201（預かり） | fb_redeem_spectra_pt_multi |
| TopShelf | Avalanche | 1,392（預かり） | fb_redeem_spectra_pt_multi |
| DeFi Dollar | Ethereum | 1,166（預かり） | fb_redeem_etherfi_eth、fb_redeem_reth_eth、fb_redeem_spectra_pt_multi |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,992,608 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,260,276 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,545,795 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,779 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 361,528,750 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,419,839 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,971,995 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 9,994,990 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 942,471 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,215,133（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,807,737（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,455,133（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,677,071（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,666,759（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,300,378（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,169,645（預かり） | keeper_paper_beefy_poly |
| Beefy | Avalanche | 1,641,577（預かり） | keeper_paper_beefy_avax |
| Beefy | Optimism | 1,635,022（預かり） | keeper_paper_beefy_op |
| Beefy | Robinhood Chain | 1,028,136（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 962,601（預かり） | 見た（12-25 作らない） |
| Beefy | Hyperliquid L1 | 543,699（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 109,910（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 92,846（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,425（預かり） | 見た（12-25 作らない） |
| Beefy | Linea | 44,458（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,535（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 35,046（預かり） | 見た（12-25 型が違う） |
| Beefy | Sei | 15,102（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,402（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,293（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,921（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,483（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,206（預かり） | 見た（12-25 作らない） |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 304,402,541（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,787,007（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,681,729（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 704,720（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 185,025（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 143,748（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 120,460（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 34,937（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,167（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,075（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,784,778（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,557（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,373,544（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,331,948（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,625,270（預かり） | 止めた単位だけ：fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,017（預かり） | 見た（12-25 作らない） |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,178,942（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 97,019（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 72,339（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,639,161（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 664,246（預かり） | fb_auction_hai_op |
| H2Odata | Ethereum | 6,069（預かり） | 見た（12-25 作らない） |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,676,323（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 194,885（預かり） | 見た（12-24 作らない） |
| Arcadia V2 | Robinhood Chain | 153,949（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,872,428（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 491,637（預かり） | fb_keeper_mento_cdp_celo |

