# まねた型 × 全チェーンの表（tools/type_by_chain.py が作る。手で書き換えない）

12-24 オーナー指示「同じチェーン同じ市場ではなく、まねた全 bot はすべて全チェーンに適用して」。
出どころは DefiLlama の公開の一覧（本家とフォーク）。金額は借入の残高（無ければ預かり）で、**推定の目安**。「単位」は bots/ の名前に型の語とチェーンの語が両方あるかの粗い突き合わせ。
「見た」＝単位は無いが、type_by_chain_skip.md に理由を書いた行（取り直さない。理由が古くなったら読み直す）。
稼ぎ手は「単位 無し」の行を、金額の大きい順に 1 行ずつ埋める（同じプロトコルの別のチェーンは同じ unit.py の設定を変えるだけで足りることが多い）。
合計 377 行、うち単位が無くまだ見ていないのは **0 行**（見て作らないと決めた・保留は 77 行）。

## Aave v3 型の清算（76 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V3 | Ethereum | 7,521,482,025 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| SparkLend | Ethereum | 1,608,807,483 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Plasma | 314,162,420 | fb_liq_aave3_plasma |
| Aave V3 | Base | 275,036,096 | live:liq_flash_l2_aave3_base、fb_liq_aave2_radiant_base |
| Aave V3 | Arbitrum | 254,879,417 | live:liq_flash_l2_aave3_arb、fb_liq_aavefork_arb、fb_liq_aavefork_arb_ee40 |
| Aave V3 | Monad | 169,885,111 | fb_liq_aave3_monad、fb_liq_aave3_neverland_monad |
| HyperLend Pooled | Hyperliquid L1 | 134,202,353 | fb_liq_hyperlend_alg_hyperevm、fb_liq_hyperlend_hyperevm |
| Aave V3 | Avalanche | 91,336,479 | fb_liq_aave3_avax、live:liq_flash_l2_aave3_avax、fb_liq_aave2_avax |
| Aave V3 | X Layer | 77,413,361 | fb_liq_aave3_xlayer |
| Aave V3 | Binance | 52,239,926 | live:liq_flash_l2_aave3_bsc、fb_liq_aavefork_bsc_cb06 |
| Seamless V2 | Ethereum | 41,439,008 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Aave V3 | Polygon | 35,092,234 | live:liq_flash_l2_aave3_poly、fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly |
| Aave V3 | Optimism | 18,455,508 | live:liq_flash_l2_aave3_op、fb_liq_aave4_op |
| RealT RMM Marketplace V2 | xDai | 14,918,378 | fb_hold_aavefork_gnosis |
| Mystic Finance Lending | Flare | 14,294,116（預かり） | 見た（12-25 Flare は単位あり） |
| Hydration Lending | HydraDX | 14,163,733 | 見た（12-24 EVM に契約を置けるの） |
| RNT Lend | Polygon | 9,408,196 | live:liq_flash_l2_aave3_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Aave V3 | xDai | 8,895,920 | fb_hold_aavefork_gnosis |
| Aave V3 | Mantle | 7,683,977 | fb_liq_aave_mantle、fb_liq_aave_mantle_agni、fb_liq_aavefork_mantle_d9a4 |
| Mystic Finance Lending | Citrea | 5,006,968（預かり） | 見た（12-25 Flare は単位あり） |
| Neverland | Monad | 4,207,322 | fb_liq_aave3_neverland_monad |
| YeiLend | Sei | 4,014,818 | fb_liq_aave3_sei |
| Aave V3 | Linea | 2,723,861 | fb_liq_aave3_linea |
| Aave V3 | MegaETH | 1,826,578 | fb_liq_aave3_megaeth |
| HypurrFi Pooled | Hyperliquid L1 | 1,793,179 | fb_liq_hypurrfi_hyperevm |
| Aave V3 | Sonic | 1,040,004 | ds_scout_liq_aave_sonic |
| Vena Finance | Fluent | 623,742 | fb_liq_aavefork_vena_fluent |
| Kinza Finance | Binance | 553,183 | live:liq_flash_l2_aave3_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Aave V3 | Celo | 455,901 | fb_liq_aave3_celo |
| Avalon Finance | Pharos | 448,089 | 見た（12-25 作らない） |
| Extra Finance Xlend | Base | 399,619 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Mystic Finance Lending | Plume Mainnet | 265,886（預かり） | 見た（12-25 Aave 型ではない） |
| Solera | Plume Mainnet | 265,886（預かり） | 見た（12-25 Aave 型ではない） |
| Aave V3 | Scroll | 176,012 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| dTRINITY dLEND | Sonic | 174,510（預かり） | ds_scout_liq_aave_sonic、ds_xvenue_split_multichain、fb_liq_euler_multi |
| dTRINITY dLEND | Fraxtal | 150,748（預かり） | 見た（12-25 単位あり） |
| SakeFinance | Soneium | 106,594 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Colend Protocol | CORE | 92,304（預かり） | 見た（12-25 作らない） |
| Amply Finance | Cronos zkEVM | 64,690 | 見た（12-25 単位あり） |
| HyperYield | Hyperliquid L1 | 64,647 | fb_redeem_spectra_pt_multi |
| Aave V3 | zkSync Era | 57,489 | fb_liq_aave3_zksync |
| HyperLend Pooled | Elysium Kinetiq | 57,188 | 見た（12-25 保留） |
| Kaskad | Robinhood Chain | 54,317 | fb_liq_aavefork_kaskad_robinhood |
| Avalon Finance | Binance | 48,737 | live:liq_flash_l2_aave3_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Kaskad | Igra | 48,030 | fb_liq_aavefork_kaskad_igra |
| dTRINITY dLEND | Ethereum | 45,964（預かり） | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Avalon Finance | Klaytn | 45,062 | fb_liq_aavefork_avalon_kaia |
| Seamless V1 | Base | 43,312 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Extra Finance Xlend | Optimism | 36,719 | live:liq_flash_l2_aave3_op、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ZeroLend Lending | Manta | 35,147（預かり） | fb_liq_aavefork_manta_2f9b |
| Seamless V2 | Base | 34,000 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Superlend | Etherlink | 28,961（預かり） | fb_liq_aavefork_superlend_etherlink |
| Avalon Finance | Merlin | 27,275（預かり） | 見た（12-24 中継にも公開ノードの一覧） |
| Avalon Finance | Bitlayer | 22,943 | 見た（12-24 Pool 0xea5c9） |
| Aave V3 | Metis | 19,818 | fb_liq_aave3_metis |
| YLDR | Arbitrum | 17,622 | live:liq_flash_l2_aave3_arb、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Vicuna Lending | Sonic | 15,115（預かり） | ds_scout_liq_aave_sonic、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Rhombus Protocol | Klaytn | 14,203 | fb_liq_aavefork_avalon_kaia |
| Aave V3 | Soneium | 11,559 | fb_liq_aave3_soneium、fb_liq_aavefork_sake_soneium |
| Avalon Finance | Plume Mainnet | 9,760 | 見た（12-25 作らない） |
| YLDR | Polygon | 8,704 | live:liq_flash_l2_aave3_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ZeroLend Lending | X Layer | 6,209（預かり） | fb_liq_aave3_xlayer |
| Avalon Finance | Arbitrum | 5,772 | live:liq_flash_l2_aave3_arb、ds_xvenue_split_multichain、fb_auction_comet_multi |
| BitFire | Mezo | 4,984 | 見た（12-24 借入 5,032 ドルだ） |
| Kinza Finance | Op_Bnb | 4,622 | fb_liq_aavefork_kinza_opbnb |
| U235 | Scroll | 4,474 | fb_liq_aave3_scroll、live:liq_flash_l2_aave3_scroll |
| Hex Bond Lending | Pulse | 4,205 | 見た（12-24 清算は許可制） |
| Zona | Robinhood Chain | 3,884 | fb_liq_aavefork_zona_robinhood |
| YLDR | Base | 2,590 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ZeroLend Lending | Hemi | 2,434（預かり） | fb_redeem_spectra_pt_multi |
| Glyph | Fraxtal | 2,296 | 見た（12-24 Aave v2 型） |
| ZeroLend Lending | Linea | 1,821（預かり） | fb_liq_aave3_linea、fb_auction_comet_multi、fb_liq_euler_multi |
| Avalon Finance | Base | 1,721 | live:liq_flash_l2_aave3_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Kinza Finance | Ethereum | 1,344 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| YLDR | Ethereum | 1,169 | fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、live:liq_flash_l2_aave3_eth |
| Solera | Hemi | 1,034（預かり） | fb_redeem_spectra_pt_multi |

## Aave v2 型の清算（37 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aave V2 | Ethereum | 11,716,700 | fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth |
| Aave V2 | Polygon | 1,582,806 | fb_liq_aave2_curve_poly、fb_liq_aave2_loop_poly、fb_liq_aave2_poly_3f4a |
| Aave V2 | Avalanche | 1,253,157 | fb_liq_aave2_avax、fb_liq_aave2_curve_avax、fb_liq_aave2_tri_avax |
| Phiat Protocol | Pulse | 733,102 | fb_liq_aave2_phiat_pls |
| Granary Finance | Base | 369,066 | fb_liq_aave2_radiant_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| KlayBank | Klaytn | 223,230 | fb_liq_aavefork_avalon_kaia |
| Harbor Market | Binance | 185,136 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_aavefork_bsc_cb06 |
| Starlay Finance | Astar | 116,620（預かり） | 見た（12-24 fb_liq_starl） |
| Granary Finance | Ethereum | 114,866 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Radiant V2 | Arbitrum | 74,146 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Radiant V2 | Ethereum | 71,674 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Radiant V1 | Arbitrum | 70,388 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Moola Market | Celo | 57,566 | fb_liq_moola_celo |
| IOLEND | IOTA EVM | 52,739 | 見た（12-25 作らない） |
| Radiant V2 | Base | 41,985 | fb_liq_aave2_radiant_base |
| Sturdy V2 | Mode | 36,435 | 見た（12-25 型が違う） |
| Lendle Pooled Markets | Mantle | 33,014 | fb_liq_lendle_mantle |
| MahaLend | Ethereum | 31,913 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| UwU Lend | Ethereum | 29,960 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Lucky Peaches | Hemi | 23,772 | fb_redeem_spectra_pt_multi |
| Granary Finance | Metis | 19,806 | 見た（12-24 作らない） |
| Granary Finance | Optimism | 19,163 | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Molend | Mode | 15,925 | 見た（12-25 作らない） |
| Lucky Peaches | Hyperliquid L1 | 11,249 | fb_redeem_spectra_pt_multi |
| Meridian Lend | Taiko | 9,108 | 見た（12-25 作らない） |
| Zarban | Arbitrum | 8,840 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Granary Finance | Arbitrum | 4,253 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Meridian Lend | Telos | 4,152 | 見た（12-25 保留） |
| SiO2 Finance | Astar | 4,144 | 見た（12-24 fb_liq_sio2_） |
| Lore Finance | Scroll | 4,079（預かり） | 見た（12-24 作らない） |
| Radiant V2 | Binance | 3,849 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_aavefork_bsc_cb06 |
| Roe Finance | Arbitrum | 2,722 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_aavefork_arb |
| Aurelius | Mantle | 2,444 | fb_liq_aavefork_mantle_d9a4 |
| Agave | xDai | 2,440 | fb_hold_aavefork_gnosis |
| Granary Finance | Fantom | 2,285 | 見た（12-24 作らない） |
| Sculptor Finance | Binance | 2,192 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_aavefork_bsc_cb06 |
| Sturdy V2 | Ethereum | 1,722 | fb_liq_aave2_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |

## Compound v2 型の清算（104 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Venus Core Pool | Binance | 189,333,894 | ds_scout_liq_venus_bsc、fb_liq_venus_bsc |
| Flux Finance | Ethereum | 34,994,159 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Benqi Lending | Avalanche | 26,621,239 | fb_liq_benqi_avax |
| Compound V2 | Ethereum | 8,675,742 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Moonwell Lending | Base | 8,264,477 | cx_base_moonwell_repeat_window、fb_liq_moonwell_base、fb_liq_moonwell_dust_base |
| Kinetic | Flare | 5,673,531 | 見た（12-24 作らない） |
| Takara Lend | Sei | 2,815,897 | fb_hold_comp2_sei |
| Drops | Ethereum | 1,301,301 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Capyfi | Ethereum | 1,115,457 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| LayerBank | Robinhood Chain | 1,085,655 | fb_liq_layerbank_robinhood |
| LayerBank | RSK | 1,062,849 | fb_liq_layerbank_rsk |
| Moonwell Lending | Ethereum | 850,475 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Rari Capital | Ethereum | 783,818（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| BearnFi | Binance | 590,269（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Venus Core Pool | Ethereum | 555,653 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Venus Core Pool | zkSync Era | 534,907 | fb_liq_venus_zksync |
| Tender Finance | Arbitrum | 485,547 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Iron Bank | Avalanche | 422,952 | ds_xvenue_split_multichain、fb_liq_euler_multi、fb_redeem_spectra_pt_multi |
| Fungify | Ethereum | 359,717 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Venus Core Pool | Arbitrum | 302,755 | fb_liq_venus_arb |
| Segment Finance | Binance | 291,204 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Capyfi | LaChain Network | 223,752 | 見た（12-25 保留） |
| Mendi Finance | Linea | 198,865 | fb_liq_mendi_linea |
| FilDA | Elastos | 181,564 | fb_liq_comp2_filda_esc |
| Aurigami | Aurora | 170,179 | fb_liq_comp2_old_aurora |
| JetFuel Finance | Binance | 154,422（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| ZebraDAO | Base | 143,042 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Moonwell Lending | Optimism | 134,588 | fb_liq_moonwell_op |
| Yam Finance | Ethereum | 107,156（預かり） | fb_redeem_yamato_eth |
| Segment Finance | BOB | 97,080 | fb_liq_comp2_segment_bob |
| Basic | IoTeX | 87,873 | fb_liq_comp2_basic_iotex |
| CREAM Lending | Binance | 77,096（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| ReactorFusion | zkSync Era | 72,056 | 見た（12-25 作らない） |
| Shoebill V2 | Manta | 65,840（預かり） | fb_liq_comp2_manta_033f |
| Percent Finance | Ethereum | 64,327（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Mesher | Ethereum | 59,949 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Iron Bank | Ethereum | 59,104（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Ape Finance | Ethereum | 51,903（預かり） | ds_arb_paper_ethereum |
| wefi | Boba | 51,874 | 見た（12-24 0x301c76e7b6） |
| dAMM Finance | Ethereum | 45,421 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| wefi | Polygon | 40,879 | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Keom Protocol | Polygon | 36,919 | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Tectonic | Cronos | 36,842 | fb_liq_tectonic_cro、fb_liq_tectonic_d_cro、fb_liq_tectonic_l_cro |
| Hundred Finance | Arbitrum | 35,299（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| wefi | XDC | 28,452 | 見た（12-25 作らない） |
| MachFi | Sonic | 28,138 | ds_xvenue_split_multichain、fb_liq_euler_multi、fb_redeem_spectra_pt_multi |
| Bastion | Aurora | 27,927 | fb_liq_bastion_aurora |
| Mimas Finance | Cronos | 25,312（預かり） | 見た（12-24 作らない） |
| ApeSwap Lending | Binance | 23,592 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Sorta Finance | Arbitrum | 22,856 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Hundred Finance | Fantom | 20,171（預かり） | 見た（12-24 作らない） |
| Deepr Finance | IOTA EVM | 20,007 | 見た（12-24 全 4 市場が値段なし） |
| Inverse Finance Frontier | Ethereum | 19,291（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Onyx Protocol | Ethereum | 17,773（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| WanLend | Wanchain | 16,878 | fb_liq_comp2_wanlend_wan |
| Torches | Kucoin | 16,326 | 見た（12-24 借金 2,615 ドル） |
| Minterest | Mantle | 15,915 | 見た（12-24 全 8 市場で） |
| Aquarius Loan | Arbitrum | 15,188（預かり） | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Demeter | Binance | 14,928 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| WePiggy | Optimism | 13,687 | ds_xvenue_split_multichain、fb_auction_comet_multi |
| WePiggy | Oasis | 13,292 | 見た（12-24 担保の割合が全部 0） |
| Peridot | Binance | 12,930 | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| FilDA | IoTeX | 12,811 | fb_liq_comp2_basic_iotex |
| Vee Finance | Avalanche | 12,749（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi、fb_redeem_spectra_pt_multi |
| Hover | Kava | 12,593 | 見た（12-24 作らない） |
| Capyfi | World Chain | 11,869 | 見た（12-24 借金 11,851 ドル） |
| Iron Bank | Optimism | 11,095 | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Capyfi | Base | 10,320 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Cozy V1 | Ethereum | 10,272 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Venus Core Pool | Base | 9,939 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Sumer.money | Goat | 9,717 | 見た（12-24 0x98ec4c9605） |
| Sumer.money | Arbitrum | 9,272 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| fMoney | Sonic | 8,805 | ds_xvenue_split_multichain、fb_liq_euler_multi、fb_redeem_spectra_pt_multi |
| Iron Bank | Fantom | 8,506（預かり） | 見た（12-24 作らない） |
| Qubit | Binance | 7,771（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| WePiggy | Arbitrum | 7,771 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| LendeXe Finance | Ethereum | 7,740 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Sonne Finance | Base | 7,517 | fb_liq_comp2_base_fd68、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Loanshark Core | Scroll | 6,870 | 見た（12-24 作らない） |
| Strike | Ethereum | 6,860（預かり） | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| QIELend | QIE | 6,791 | 見た（12-24 0x69a31e3d36） |
| Mesher | Klaytn | 5,560（預かり） | 見た（12-25 作らない） |
| Agora | Metis | 5,037（預かり） | 見た（12-24 作らない） |
| Segment Finance | Op_Bnb | 4,926 | 見た（12-24 全 5 市場が値段なし） |
| WePiggy | Ethereum | 4,632 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| FilDA | Bittorrent | 4,382 | fb_liq_comp2_filda_btt |
| Lodestar V1 | Arbitrum | 4,364 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| MetaLend | Ronin | 3,503 | 見た（12-24 借金 2 ドル・担保の割） |
| Qubit | Klaytn | 3,025（預かり） | 見た（12-24 2022 年の攻撃の後で） |
| Sumer.money | Berachain | 2,974 | fb_liq_euler_multi、fb_liq_sumer_bera |
| Tropykus RSK | RSK | 2,943 | 見た（12-24 中の値段では借金 386） |
| Hundred Finance | Polygon | 2,360（預かり） | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| ENZO Finance | Bitlayer | 2,286 | 見た（12-24 借金 0 ドル） |
| CREAM Lending | Polygon | 2,150 | fb_liq_comp2_old_poly、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Minterest | Ethereum | 1,727 | fb_liq_comp2_eth_de2a、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Shoebill V2 | WEMIX | 1,561 | 見た（12-24 借金 16,681 ドル） |
| Lodestar V0 | Arbitrum | 1,439 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| CREAM Lending | Arbitrum | 1,429 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| Sumer.money | CORE | 1,336 | 見た（12-25 作らない） |
| Shoebill V2 | zkLink | 1,288 | 見た（12-25 作らない） |
| Venus Core Pool | Op_Bnb | 1,126 | 見た（12-24 全 5 市場が値段なし） |
| ZenoLend | ApeChain | 1,046（預かり） | 見た（12-24 借金 98,470 ドル） |
| SolidLizard Lending | Arbitrum | 1,011 | fb_liq_comp2_old_arb、fb_liq_comp2_small_arb、ds_xvenue_split_multichain |
| wefi | Linea | 1,008 | fb_auction_comet_multi、fb_liq_euler_multi |

## Compound v3（Comet）の清算・買い取り（8 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Compound V3 | Ethereum | 405,569,161 | fb_auction_comet_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Compound V3 | Arbitrum | 15,153,088 | cx_arbitrum_compound_dust |
| Compound V3 | Base | 5,668,870 | fb_auction_comet_multi、ds_xvenue_split_multichain、fb_redeem_spectra_pt_multi |
| Compound V3 | Optimism | 1,886,632 | fb_auction_comet_multi、ds_xvenue_split_multichain |
| Compound V3 | Polygon | 950,176 | fb_auction_comet_multi、ds_xvenue_split_multichain |
| Compound V3 | Unichain | 56,606 | ds_xvenue_split_multichain、fb_liq_euler_multi |
| Compound V3 | Mantle | 52,453（預かり） | 見た（12-24 同じく CHAINS に） |
| Compound V3 | Linea | 10,113 | fb_auction_comet_multi、fb_liq_euler_multi |

## Morpho の清算（24 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Morpho Blue | Ethereum | 1,661,467,724 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Base | 1,511,736,390 | cx_base_morpho_profit_audit、cx_morpho_base_single_pool、fb_liq_morphopre_base |
| Morpho Blue | Robinhood Chain | 535,983,559 | fb_morpho_hold_robinhood |
| Morpho Blue | Stable | 154,294,380 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Arbitrum | 107,616,825 | fb_liq_morpho_arb、fb_liq_morpho_major_arb、fb_morpho_hold_arb |
| Morpho Blue | Arc | 74,676,169 | fb_liq_morpho_arc |
| Morpho Blue | X Layer | 71,769,155 | fb_liq_morpho_sp_xlayer、fb_liq_morpho_xlayer |
| Morpho Blue | Monad | 69,700,787 | fb_liq_morpho_monad |
| Morpho Blue | Hyperliquid L1 | 39,996,461 | fb_liq_morpho_hyperevm |
| Morpho Blue | Pharos | 31,332,782 | fb_liq_morpho_stable_pharos |
| Morpho Blue | Flare | 11,195,566 | fb_liq_morpho_flr |
| Morpho Blue | World Chain | 6,170,137 | 見た（12-24 公開ノードが道具に無く、） |
| Morpho Blue | Katana | 4,104,045 | fb_liq_morpho_katana |
| Morpho Blue | Etherlink | 3,320,950 | 見た（12-25 作らない） |
| Lido Lend | Ethereum | 1,793,956 | cx_eth_morpho_venue_split_scout、cx_morpho_eth_dust_mirror、ds_scout_liq_morpho_eth |
| Morpho Blue | Citrea | 1,594,714 | 見た（12-25 作らない） |
| Morpho Blue | Optimism | 734,189 | fb_liq_morpho_op |
| Morpho Blue | Polygon | 601,127 | fb_liq_morpho_polygon |
| Morpho Blue | Unichain | 370,244 | fb_liq_morpho_unichain |
| Morpho Blue | Plume Mainnet | 242,103 | fb_liq_morpho_plume |
| Morpho Blue | XDC | 132,765 | fb_liq_morpho_xdc |
| Morpho Blue | Klaytn | 26,701 | fb_liq_morpho_kaia |
| Morpho Blue | Tempo | 10,463 | 見た（12-24 借金は cbBTC→pa） |
| Morpho Blue | MegaETH | 1,495 | 見た（12-24 借金は wiTRY→US） |

## Euler v2 の清算（13 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Euler V2 | Monad | 28,981,817 | fb_liq_euler_monad |
| Euler V2 | Avalanche | 17,079,301 | fb_liq_euler_multi |
| Euler V2 | Sonic | 13,716,239 | fb_liq_euler_multi |
| Euler V2 | Binance | 11,845,870 | fb_liq_euler_multi |
| Euler V2 | Ethereum | 11,420,070 | cx_euler_eth_single_liquidator_scout、fb_liq_euler_multi |
| Euler V2 | Base | 3,038,170 | fb_liq_euler_base_c64f |
| Euler V2 | Unichain | 451,609 | fb_liq_euler_multi |
| Euler V2 | Plasma | 400,317 | fb_liq_euler_multi |
| Poppie | Binance | 190,735（預かり） | fb_liq_euler_multi、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Euler V2 | Hyperliquid L1 | 174,273 | fb_liq_euler_hyperevm_f9bb |
| Euler V2 | Arbitrum | 148,188 | fb_liq_euler_arb_0a1e |
| Euler V2 | Linea | 106,399 | fb_liq_euler_multi |
| Euler V2 | Berachain | 4,264 | fb_liq_euler_multi |

## Silo の清算（7 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Silo V2 | Arbitrum | 1,346,468 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Sonic | 1,299,350（預かり） | fb_liq_silo2_sonic |
| Silo V2 | Ethereum | 402,734 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Silo V1 | Arbitrum | 337,329 | fb_liq_silo1_all_arb、fb_liq_silo1_arb、fb_liq_silo2_arb |
| Silo V2 | Avalanche | 216,245 | fb_liq_silo2_avax |
| Silo V1 | Ethereum | 76,503 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Silo V1 | Optimism | 16,246 | fb_liq_silo1_op |

## Liquity 型の償還・清算（47 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Liquity V1 | Ethereum | 103,024,205（預かり） | fb_keeper_liquity2_eth |
| Liquity V2 | Ethereum | 46,980,012（預かり） | fb_keeper_liquity2_eth |
| Felix CDP | Hyperliquid L1 | 13,485,050（預かり） | fb_keeper_felix_hyperevm |
| Enosys Loans | Flare | 2,753,536（預かり） | fb_keeper_enosys_flr |
| LiquidLoans | Pulse | 1,551,223（預かり） | fb_keeper_liquidloans_pls |
| Threshold thUSD | Ethereum | 1,057,248（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| POWERCITY Earn Protocol | Pulse | 831,188（預かり） | fb_keeper_powercity_pls |
| JPY DeFi | Ethereum | 758,131（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| Sable Finance | Binance | 387,939（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi、ds_thin_backrun_bsc_multi |
| USDFC | Filecoin | 334,165（預かり） | 見た（12-24 清算の報酬も償還も na） |
| Incprinter | Pulse | 288,616（預かり） | 見た（12-25 単位あり） |
| Gravita Protocol | Ethereum | 246,582（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| Lybra V1 | Ethereum | 218,716（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| Asymmetry USDaf | Ethereum | 216,859（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| PrismaLST | Ethereum | 191,236（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| xDollar | IoTeX | 172,249（預かり） | 見た（12-24 Trove 3 個） |
| Powercity Flex Protocol | Pulse | 170,679（預かり） | fb_keeper_powercity_pls |
| Preon Finance | Arbitrum | 151,253（預かり） | fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Ethos Reserve | Optimism | 137,947（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| DeFi Franc | Ethereum | 130,949（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| PolyQuity | Polygon | 89,397（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Quill Finance | Scroll | 66,779（預かり） | fb_keeper_quill_scroll |
| Nerite | Arbitrum | 42,844（預かり） | fb_keeper_nerite_arb |
| Base Dollar | Base | 34,350（預かり） | fb_redeem_base_6b29、cx_base_bridged_usdc_liq、cx_base_cbeth_reversal_window |
| Fluid Protocol | Fuel | 32,014（預かり） | 見た（12-24 EVM ではない） |
| Lybra V2 | Ethereum | 27,905（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| Fluity | Binance | 22,878（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi、ds_thin_backrun_bsc_multi |
| Preon Finance | Polygon | 20,801（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Meridian Finance | Telos | 18,034（預かり） | 見た（12-24 Trove 1 個） |
| Stabilize | Avalanche | 17,429（預かり） | fb_keeper_stabilize_avax |
| Vaultedge | Base | 16,214（預かり） | fb_redeem_base_6b29、fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain |
| Raft | Ethereum | 12,893（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| MahaDAO Arth | Ethereum | 12,706（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| TopShelf | Binance | 11,445（預かり） | fb_redeem_lai_bsc、fb_redeem_spectra_pt_multi、ds_thin_backrun_bsc_multi |
| xDollar | Ethereum | 10,423（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| Teddy Cash | Avalanche | 9,377（預かり） | fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Vesta Finance | Arbitrum | 7,693（預かり） | fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain、fb_auction_comet_multi |
| xDollar | Arbitrum | 4,899（預かり） | fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Gravita Protocol | Optimism | 4,124（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Money Protocol | RSK | 3,953（預かり） | 見た（12-24 借金 2,208・担保 ） |
| zkUSD | Linea | 3,932（預かり） | fb_redeem_zkusd_linea |
| Alternity | Ethereum | 3,224（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |
| xDollar | Polygon | 2,546（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Aurelius | Mantle | 2,444 | 見た（12-24 担保 5 つとも Tro） |
| xDollar | Avalanche | 2,186（預かり） | fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| TopShelf | Avalanche | 1,389（預かり） | fb_redeem_spectra_pt_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| DeFi Dollar | Ethereum | 1,167（預かり） | fb_redeem_etherfi_eth、fb_redeem_spectra_pt_multi、fb_redeem_yamato_eth |

## Dolomite の清算（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Dolomite | Ethereum | 83,908,578 | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Dolomite | Arbitrum | 6,227,966 | fb_liq_dolomite_arb |
| Dolomite | Berachain | 1,544,994 | fb_liq_dolomite_bera |
| Dolomite | Mantle | 2,744 | 見た（12-24 DolomiteMarg） |

## Fluid の清算（5 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Fluid Lending | Ethereum | 359,832,556 | fb_liq_fluid_eth |
| Fluid Lending | Arbitrum | 99,422,142 | fb_liq_fluid_arb |
| Fluid Lending | Plasma | 15,964,242 | fb_liq_fluid_plasma |
| Fluid Lending | Base | 9,908,325 | fb_liq_fluid_base |
| Fluid Lending | Polygon | 939,712 | fb_liq_fluid_poly |

## 金庫の harvest の報酬（Beefy 型）（25 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Beefy | Ethereum | 29,899,317（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Beefy | Base | 10,709,010（預かり） | keeper_paper_beefy_base |
| Beefy | Binance | 5,356,529（預かり） | keeper_paper_beefy_bsc |
| Beefy | Arbitrum | 4,618,739（預かり） | keeper_paper_beefy_arb |
| Beefy | Fraxtal | 3,665,360（預かり） | 見た（12-24 作らない） |
| Beefy | Monad | 3,634,696（預かり） | fb_redeem_spectra_pt_multi |
| Beefy | Polygon | 2,157,903（預かり） | keeper_paper_beefy_poly |
| Beefy | Optimism | 1,626,266（預かり） | keeper_paper_beefy_op |
| Beefy | Avalanche | 1,620,156（預かり） | keeper_paper_beefy_avax |
| Beefy | Robinhood Chain | 1,019,549（預かり） | 見た（12-25 作らない） |
| Beefy | Plasma | 961,985（預かり） | fb_liq_euler_multi |
| Beefy | Hyperliquid L1 | 538,411（預かり） | fb_redeem_spectra_pt_multi |
| Beefy | Sonic | 109,941（預かり） | keeper_paper_beefy_sonic |
| Beefy | Metis | 92,912（預かり） | keeper_paper_beefy_metis |
| Arrowfarm | Robinhood Chain | 51,252（預かり） | 見た（12-25 作らない） |
| Beefy | Linea | 43,902（預かり） | keeper_paper_beefy_linea |
| Circuit Protocol | Mantle | 40,095（預かり） | keeper_paper_beefy_mantle |
| HyperBloom | Hyperliquid L1 | 34,610（預かり） | fb_redeem_spectra_pt_multi |
| Beefy | Sei | 14,873（預かり） | 見た（12-25 作らない） |
| Beefy | MegaETH | 14,431（預かり） | 見た（12-25 作らない） |
| Beefy | zkSync Era | 13,159（預かり） | keeper_paper_beefy_zksync |
| Beefy | Mantle | 7,829（預かり） | keeper_paper_beefy_mantle |
| Beefy | Arc | 4,312（預かり） | 見た（12-25 作らない） |
| Beefy | Berachain | 4,165（預かり） | fb_liq_euler_multi |
| Magik Farm | Avalanche | 1,064（預かり） | keeper_paper_beefy_avax、ds_xvenue_split_multichain、fb_liq_euler_multi |

## ロックの期限切れの追い出し・報酬の回収（Convex 型）（10 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Convex Finance | Ethereum | 301,747,084（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_keeper_vlcvx_kick_eth |
| Convex Finance | Fraxtal | 4,783,001（預かり） | 見た（12-25 作らない） |
| Equilibria | Ethereum | 4,535,705（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_keeper_vlcvx_kick_eth |
| Convex Finance | Arbitrum | 696,600（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_redeem_spectra_pt_multi |
| Equilibria | Binance | 185,920（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Liquis | Ethereum | 144,952（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_keeper_vlcvx_kick_eth |
| Convex Finance | Polygon | 119,097（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Equilibria | Arbitrum | 34,666（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_redeem_spectra_pt_multi |
| Quoll | Binance | 2,042（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |
| Equilibria | Sonic | 1,075（預かり） | ds_xvenue_split_multichain、fb_liq_euler_multi、fb_redeem_spectra_pt_multi |

## 報酬の回収（Aura 型）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Aura | Ethereum | 7,694,117（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Wombex Finance | Binance | 2,549（預かり） | ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain、fb_liq_euler_multi |

## 指数の組み替えの競売（Reserve の Folio）（4 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reserve Protocol | Ethereum | 33,243,032（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Reserve Protocol | Base | 3,248,868（預かり） | fb_auction_folio_base、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Reserve Protocol | Binance | 1,600,265（預かり） | fb_auction_folio_bsc、ds_thin_backrun_bsc_multi、ds_xvenue_split_multichain |
| Reserve Protocol | Arbitrum | 8,017（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_redeem_spectra_pt_multi |

## 指数の緊急の巻き戻しの報酬（Index Coop の ripcord）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Index Coop | Ethereum | 7,028,271（預かり） | fb_keeper_ripcord_eth、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Index Coop | Arbitrum | 91,982（預かり） | fb_keeper_ripcord_arb、ds_xvenue_split_multichain、fb_auction_comet_multi |
| Index Coop | Base | 70,389（預かり） | fb_keeper_ripcord_base、ds_xvenue_split_multichain、fb_auction_comet_multi |

## 担保の競売（RAI・HAI 型）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Reflexer | Ethereum | 1,604,880（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |
| Lets Get HAI | Optimism | 653,141（預かり） | fb_auction_hai_op、ds_xvenue_split_multichain、fb_auction_comet_multi |
| H2Odata | Ethereum | 6,051（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi、fb_liq_euler_multi |

## 清算の競売の始めと終わりの報酬（Arcadia）（3 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Arcadia V2 | Base | 3,656,154（預かり） | fb_keeper_arcadia_base |
| Arcadia V2 | Optimism | 193,608（預かり） | ds_xvenue_split_multichain、fb_auction_comet_multi |
| Arcadia V2 | Robinhood Chain | 153,616（預かり） | 見た（12-25 作らない） |

## 為替プールの補充（Mento v3）（2 行）

| プロトコル | チェーン | 金額（ドル） | 単位 |
|---|---|---|---|
| Mento V3 | Monad | 2,865,943（預かり） | fb_redeem_spectra_pt_multi |
| Mento V3 | Celo | 491,195（預かり） | fb_keeper_mento_cdp_celo |

