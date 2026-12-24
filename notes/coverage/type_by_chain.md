# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **18 行**（見て作らないと決めた・保留は 117 行）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,563,451,128 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,612,685,453 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,202,147 | fb_liq_aave3_plasma |
| Aave V3 | Base | 277,089,237 | live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 256,564,232 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,934,178 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 135,255,417 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,898,186 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,509,896 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,344,668 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,469,887 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,230,568 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,646,735 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,920,269 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,353,633（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,216,497 | 見た（12-24 EVM に契約を置けるの） |
| RNT Lend | Polygon | 9,408,801 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| Aave V3 | xDai | 8,906,983 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,685,042 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 4,977,422（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,212,123 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,091,316 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,763,103 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,835,665 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,782,012 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,040,369 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,732 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 555,286 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Extra Finance Xlend | Base | 534,671 | live:liq_flash_l2_aave3_base |
| Aave V3 | Celo | 456,497 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,080 | 見た（12-25 作らない） |
| Solera | Plume Mainnet | 265,907（預かり） | 見た（12-25 Aave 型ではない） |
| Mystic Finance Lending | Plume Mainnet | 265,907（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,315 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,775（預かり） | ds_scout_liq_aave_sonic |
| dTRINITY dLEND | Fraxtal | 150,878（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,609 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 92,304（預かり） | 見た（12-25 作らない） |
| HyperYield | Hyperliquid L1 | 65,479 | 見た（12-25 作らない） |
| Amply Finance | Cronos zkEVM | 64,690 | 見た（12-25 単位あり） |
| Aave V3 | zkSync Era | 57,601 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,184 | **無し** |
| Kaskad | Robinhood Chain | 54,552 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 49,308 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Kaskad | Igra | 48,034 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 46,835（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 45,049 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 43,619 | live:liq_flash_l2_aave3_base |
| Extra Finance Xlend | Optimism | 37,192 | live:liq_flash_l2_aave3_op |
| ZeroLend Lending | Manta | 35,147（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,512 | live:liq_flash_l2_aave3_base |
| Superlend | Etherlink | 28,961（預かり） | fb_liq_aavefork_superlend_etherlink |
| Avalon Finance | Merlin | 27,407（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Avalon Finance | Bitlayer | 23,081 | 見た（12-24 Pool 0xea5c9） |
| Aave V3 | Metis | 19,820 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,622 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Vicuna Lending | Sonic | 15,115（預かり） | ds_scout_liq_aave_sonic |
| Rhombus Protocol | Klaytn | 14,114 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,560 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,761 | **無し** |
| YLDR | Polygon | 8,704 | live:liq_flash_l2_aave3_poly、fb_liq_aavefork_poly_15ec |
| ZeroLend Lending | X Layer | 6,209（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,836 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| BitFire | Mezo | 4,984 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,637 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,474 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,249 | 見た（12-24 清算は許可制） |
| Zona | Robinhood Chain | 3,884 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,590 | live:liq_flash_l2_aave3_base |
| ZeroLend Lending | Hemi | 2,434（預かり） | 見た（12-24 Pool 0xdb7e0） |
| Glyph | Fraxtal | 2,296 | 見た（12-24 Aave v2 型） |
| ZeroLend Lending | Linea | 1,821（預かり） | fb_liq_aave3_linea |
| Avalon Finance | Base | 1,739 | live:liq_flash_l2_aave3_base |
| Kinza Finance | Ethereum | 1,364 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,169 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,045（預かり） | **無し** |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,772,311 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,585,108 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,253,911 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 734,945 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 378,251 | fb_liq_aave2_radiant_base |
| KlayBank | Klaytn | 224,916 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 187,085 | fb_liq_aavefork_bsc_cb06 |
| Granary Finance | Ethereum | 117,304 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Starlay Finance | Astar | 116,615（預かり） | 見た（12-24 fb_liq_starl） |
| Radiant V2 | Arbitrum | 74,622 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Radiant V2 | Ethereum | 72,683 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Radiant V1 | Arbitrum | 70,562 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Moola Market | Celo | 57,561 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,739 | 見た（12-25 作らない） |
| Radiant V2 | Base | 42,277 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,435 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 33,014 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| UwU Lend | Ethereum | 29,960 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |
| Lucky Peaches | Hemi | 23,772 | 見た（12-25 作らない） |
| Granary Finance | Metis | 19,835 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,206 | 見た（12-24 作らない） |
| Molend | Mode | 15,925 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,249 | 見た（12-25 作らない） |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,840 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Granary Finance | Arbitrum | 4,322 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,144 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,081（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,875 | fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,773 | fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aurelius | Mantle | 2,487 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,440 | fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,336 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,197 | fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,722 | fb_liq_aave2_eth、fb_liq_aavefork_dlend_eth |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 190,066,169 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,993,906 | fb_liq_comp2_eth_de2a |
| Benqi Lending | Avalanche | 26,840,461 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,686,174 | fb_liq_comp2_eth_de2a |
| Moonwell Lending | Base | 8,332,814 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,718,948 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,834,785 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,301,301 | fb_liq_comp2_eth_de2a |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a |
| LayerBank | RSK | 1,063,230 | fb_liq_layerbank_rsk |
| LayerBank | Robinhood Chain | 937,957 | fb_liq_layerbank_robinhood |
| Moonwell Lending | Ethereum | 859,095 | fb_liq_comp2_eth_de2a |
| Rari Capital | Ethereum | 786,940（預かり） | fb_liq_comp2_eth_de2a |
| BearnFi | Binance | 588,197（預かり） | 見た（12-25 貸し借りではない） |
| Venus Core Pool | Ethereum | 558,462 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | zkSync Era | 540,812 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 485,547 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Iron Bank | Avalanche | 422,952 | 見た（12-25 作らない） |
| Fungify | Ethereum | 359,717 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Arbitrum | 303,365 | fb_liq_venus_arb |
| Segment Finance | Binance | 295,761 | 見た（12-25 作らない） |
| Capyfi | LaChain Network | 223,752 | **無し** |
| Mendi Finance | Linea | 200,334 | fb_liq_mendi_linea |
| FilDA | Elastos | 181,564 | **無し** |
| Aurigami | Aurora | 172,956 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 154,422（預かり） | 見た（12-25 貸し借りではない） |
| ZebraDAO | Base | 143,042 | fb_liq_comp2_base_fd68 |
| Moonwell Lending | Optimism | 135,991 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 107,156（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 98,079 | fb_liq_comp2_segment_bob |
| Basic | IoTeX | 87,873 | fb_liq_comp2_basic_iotex |
| CREAM Lending | Binance | 77,096（預かり） | 見た（12-24 全 47 市場で担保の割） |
| ReactorFusion | zkSync Era | 73,554 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 65,840（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 64,327（預かり） | fb_liq_comp2_eth_de2a |
| Mesher | Ethereum | 59,949 | fb_liq_comp2_eth_de2a |
| Iron Bank | Ethereum | 59,104（預かり） | fb_liq_comp2_eth_de2a |
| Ape Finance | Ethereum | 51,903（預かり） | ds_arb_paper_ethereum |
| wefi | Boba | 51,874 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,421 | fb_liq_comp2_eth_de2a |
| wefi | Polygon | 40,879 | fb_liq_comp2_old_poly |
| Keom Protocol | Polygon | 36,919 | fb_liq_comp2_old_poly |
| Tectonic | Cronos | 36,859 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,299（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | XDC | 28,452 | **無し** |
| MachFi | Sonic | 28,138 | 見た（12-24 作らない） |
| Bastion | Aurora | 27,973 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,312（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,592 | 見た（12-24 全 10 市場が値段なし） |
| Sorta Finance | Arbitrum | 22,856 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Hundred Finance | Fantom | 20,171（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 19,930 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,291（預かり） | fb_liq_comp2_eth_de2a |
| Onyx Protocol | Ethereum | 17,773（預かり） | fb_liq_comp2_eth_de2a |
| Torches | Kucoin | 16,326 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,915 | 見た（12-24 全 8 市場で） |
| Aquarius Loan | Arbitrum | 15,456（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| WanLend | Wanchain | 14,976 | **無し** |
| Demeter | Binance | 14,928 | 見た（12-24 借金 14,930 ドル） |
| WePiggy | Optimism | 13,731 | 見た（12-24 借金 13,747 ドル） |
| WePiggy | Oasis | 13,295 | 見た（12-24 担保の割合が全部 0） |
| Peridot | Binance | 12,999 | 見た（12-24 借金 11,665 ドル） |
| FilDA | IoTeX | 12,811 | fb_liq_comp2_basic_iotex |
| Vee Finance | Avalanche | 12,749（預かり） | **無し** |
| Hover | Kava | 12,593 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,869 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 11,095 | 見た（12-24 借金 11,182 ドル） |
| Capyfi | Base | 10,320 | fb_liq_comp2_base_fd68 |
| Cozy V1 | Ethereum | 10,272 | fb_liq_comp2_eth_de2a |
| Venus Core Pool | Base | 9,948 | fb_liq_comp2_base_fd68 |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| fMoney | Sonic | 8,805 | 見た（12-24 0xd41e9fa6ec） |
| Iron Bank | Fantom | 8,506（預かり） | 見た（12-24 作らない） |
| WePiggy | Arbitrum | 7,777 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Qubit | Binance | 7,771（預かり） | **無し** |
| LendeXe Finance | Ethereum | 7,740 | fb_liq_comp2_eth_de2a |
| Sonne Finance | Base | 7,517 | fb_liq_comp2_base_fd68 |
| Loanshark Core | Scroll | 6,870 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,860（預かり） | fb_liq_comp2_eth_de2a |
| QIELend | QIE | 6,772 | 見た（12-24 0x69a31e3d36） |
| Mesher | Klaytn | 5,560（預かり） | **無し** |
| Agora | Metis | 5,080（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,930 | 見た（12-24 全 5 市場が値段なし） |
| WePiggy | Ethereum | 4,661 | fb_liq_comp2_eth_de2a |
| FilDA | Bittorrent | 4,382 | **無し** |
| Lodestar V1 | Arbitrum | 4,364 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| MetaLend | Ronin | 3,511 | 見た（12-24 借金 2 ドル・担保の割） |
| Qubit | Klaytn | 3,025（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Sumer.money | Berachain | 2,974 | **無し** |
| Tropykus RSK | RSK | 2,955 | 見た（12-24 中の値段では借金 386） |
| Hundred Finance | Polygon | 2,360（預かり） | fb_liq_comp2_old_poly |
| ENZO Finance | Bitlayer | 2,286 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,150 | fb_liq_comp2_old_poly |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_eth_de2a |
| Shoebill V2 | WEMIX | 1,561 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,439 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| CREAM Lending | Arbitrum | 1,429 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| Sumer.money | CORE | 1,336 | **無し** |
| Shoebill V2 | zkLink | 1,288 | **無し** |
| Venus Core Pool | Op_Bnb | 1,126 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,046（預かり） | 見た（12-24 借金 98,470 ドル） |
| SolidLizard Lending | Arbitrum | 1,011 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb |
| wefi | Linea | 1,008 | **無し** |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 406,436,288 | fb_auction_comet_multi |
| Compound V3 | Arbitrum | 15,167,358 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,702,007 | fb_auction_comet_multi |
| Compound V3 | Optimism | 1,901,066 | fb_auction_comet_multi |
| Compound V3 | Polygon | 950,272 | fb_auction_comet_multi |
| Compound V3 | Unichain | 56,810 | fb_auction_comet_multi |
| Compound V3 | Mantle | 52,459（預かり） | fb_auction_comet_multi |
| Compound V3 | Linea | 10,114 | fb_auction_comet_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,662,541,200 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,511,834,490 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 536,040,952 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,261,507 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 107,620,939 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | Arc | 74,671,385 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 71,755,766 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,911,416 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 40,027,873 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,319,412 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,239,589 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,184,487 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,106,168 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,321,312 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,820,659 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,585,304 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 743,480 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,183 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 377,690 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,105 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,756 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,701 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,464 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,503 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 29,139,006 | fb_liq_euler_monad、fb_liq_euler_multi |
| Euler V2 | Avalanche | 17,087,420 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,725,947 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,846,938 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,427,923 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_multi |
| Euler V2 | Base | 3,050,292 | fb_liq_euler_base_c64f、fb_liq_euler_multi |
| Euler V2 | Unichain | 458,048 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,289 | fb_liq_euler_multi |
| Poppie | Binance | 190,638（預かり） | fb_liq_euler_multi |
| Euler V2 | Hyperliquid L1 | 174,197 | fb_liq_euler_hyperevm_f9bb、fb_liq_euler_multi |
| Euler V2 | Arbitrum | 148,212 | fb_liq_euler_arb_0a1e、fb_liq_euler_multi |
| Euler V2 | Linea | 107,806 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,264 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,467 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,299,642（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,727 | 見た（12-24 作らない） |
| Silo V1 | Arbitrum | 340,310 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,304 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 76,515 | 見た（12-25 作らない） |
| Silo V1 | Optimism | 16,369 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 104,613,284（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 47,843,146（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,434,468（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,805,904（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,575,421（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,079,675（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| POWERCITY Earn Protocol | Pulse | 831,188（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 760,805（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Sable Finance | Binance | 392,540（預かり） | fb_redeem_lai_bsc |
| USDFC | Filecoin | 340,192（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 288,616（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 250,280（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Lybra V1 | Ethereum | 220,960（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Asymmetry USDaf | Ethereum | 217,125（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| PrismaLST | Ethereum | 197,178（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| xDollar | IoTeX | 172,249（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 170,679（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 151,253（預かり） | 見た（12-24 TroveManager） |
| Ethos Reserve | Optimism | 137,947（預かり） | 見た（12-24 割れても清算が通らない） |
| DeFi Franc | Ethereum | 133,767（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| PolyQuity | Polygon | 89,560（預かり） | 見た（12-24 WMATIC の市場） |
| Quill Finance | Scroll | 66,779（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 43,377（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,350（預かり） | fb_redeem_base_6b29、cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window |
| Fluid Protocol | Fuel | 32,598（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,905（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Fluity | Binance | 23,555（預かり） | fb_redeem_lai_bsc |
| Preon Finance | Polygon | 20,801（預かり） | 見た（12-24 TroveManager） |
| Meridian Finance | Telos | 18,034（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,429（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,214（預かり） | fb_redeem_base_6b29 |
| Raft | Ethereum | 12,893（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| MahaDAO Arth | Ethereum | 12,706（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| TopShelf | Binance | 11,445（預かり） | fb_redeem_lai_bsc |
| xDollar | Ethereum | 10,423（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| Teddy Cash | Avalanche | 9,377（預かり） | 見た（12-24 Trove 1 個） |
| Vesta Finance | Arbitrum | 7,833（預かり） | 見た（12-24 gOHM 1 個） |
| xDollar | Arbitrum | 4,899（預かり） | 見た（12-24 Trove 1 個） |
| Gravita Protocol | Optimism | 4,210（預かり） | 見た（12-24 WETH 1 個） |
| Money Protocol | RSK | 3,953（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,932（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,224（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |
| xDollar | Polygon | 2,546（預かり） | 見た（12-24 Trove 1 個） |
| Aurelius | Mantle | 2,487 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,186（預かり） | 見た（12-24 Trove 1 個） |
| TopShelf | Avalanche | 1,389（預かり） | 見た（12-24 Trove 1 個） |
| DeFi Dollar | Ethereum | 1,167（預かり） | fb_redeem_etherfi_eth、fb_redeem_yamato_eth、fb_keeper_liquity2_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,911,810 | 見た（12-24 作らない） |
| Dolomite | Arbitrum | 6,301,105 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,545,208 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,784 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 355,831,667 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,531,422 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,882,021 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 9,991,039 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 943,639 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 30,123,172（預かり） | 見た（12-24 作らない） |
| Beefy | Base | 10,778,348（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,418,485（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,669,077（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,676,095（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,640,624（預かり） | 見た（12-25 作らない） |
| Beefy | Polygon | 2,170,530（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,638,393（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,631,094（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,022,205（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 962,304（預かり） | 見た（12-25 作らない） |
| Beefy | Hyperliquid L1 | 540,848（預かり） | 見た（12-25 作らない） |
| Beefy | Sonic | 110,228（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 93,055（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,252（預かり） | **無し** |
| Beefy | Linea | 44,476（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,095（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,789（預かり） | **無し** |
| Beefy | Sei | 15,138（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,510（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,302（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,912（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,319（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,172（預かり） | 見た（12-25 作らない） |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 303,056,392（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Fraxtal | 4,791,729（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,661,457（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Arbitrum | 700,918（預かり） | 見た（12-25 作らない） |
| Equilibria | Binance | 185,985（預かり） | 見た（12-25 作らない） |
| Liquis | Ethereum | 144,952（預かり） | fb_keeper_vlcvx_kick_eth、fb_keeper_vlcvx_lean_eth |
| Convex Finance | Polygon | 120,035（預かり） | 見た（12-25 作らない） |
| Equilibria | Arbitrum | 34,933（預かり） | 見た（12-25 作らない） |
| Quoll | Binance | 2,042（預かり） | 見た（12-25 作らない） |
| Equilibria | Sonic | 1,075（預かり） | 見た（12-25 作らない） |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,806,151（預かり） | 見た（12-25 作らない） |
| Wombex Finance | Binance | 2,555（預かり） | 見た（12-25 作らない） |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,321,516（預かり） | 見た（12-24 作らない） |
| Reserve Protocol | Base | 3,268,138（預かり） | fb_auction_folio_base |
| Reserve Protocol | Binance | 1,606,565（預かり） | fb_auction_folio_bsc |
| Reserve Protocol | Arbitrum | 8,016（預かり） | 見た（12-25 作らない） |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,174,431（預かり） | fb_keeper_ripcord_eth |
| Index Coop | Arbitrum | 95,768（預かり） | fb_keeper_ripcord_arb |
| Index Coop | Base | 74,273（預かり） | fb_keeper_ripcord_base |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,628,838（預かり） | 見た（12-24 作らない） |
| Lets Get HAI | Optimism | 666,694（預かり） | fb_auction_hai_op |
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
| Mento V3 | Monad | 2,870,125（預かり） | 見た（12-25 やはり作らない） |
| Mento V3 | Celo | 491,664（預かり） | fb_keeper_mento_cdp_celo |

