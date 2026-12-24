# 調査の表でまだ判定の無い Lending の行を、Pool の借金で見た（2026-12-24 13:46〜14:03 JST、scout-fable-pc）

仮説：調査の表（status/llama_survey）で候補 0・判定なしの Lending の行（tools/scout_batch_llama_unseen.py で 115 行）に、清算の印が台帳に出ていないのに借金の残る Aave 型の Pool がある。
測定：EVM の行のうち Pool の番地が分かるものを、tools/scout_batch_debtcover.py の market_debt（公開ノードの eth_call。変動の借金トークンの totalSupply × 値段の係）で読んだ。13:46 JST の latest。

| チェーン | 行（TVL） | 読んだ Pool | 変動の借金（USD） | 通貨の数（読めない数） | 台帳の清算 | 判定 |
|---|---|---|---|---|---|---|
| ethereum | ZeroLend Lending（178 万ドル・adapter_unreadable） | 0x3bc3d34c32cc98bf098d832364df8a222bbab4c0 | 0.0 | 12（3） | 行なし | 取れない（借金 0＝畳まれている） |
| linea | ZeroLend（同じ親） | 0x2f9bb73a8e98793e26cb2f6c4ad037bdf1c6b269 | 0.0 | 20（0） | 7 日 29 件は別の Pool 0xc6ff96ae（Aave v3） | 取れない（借金 0） |
| zksync | ZeroLend（同じ親） | 0x4d9429246ea989c9cee203b43f6d1c7d83e3b8f8 | 335,853 | 21（0） | 行なし（Aave v3 の 0x78e30497 は 7 日 7 件） | 取れない（21 通貨とも paused。下） |
| base | Seamless V1（43 万ドル・adapter_unreadable） | 0x8f44fd754285aa6a2b8b9b97739b79746e0475a7 | 43,217 | 18（0） | - | 取れない（小さい。protocols/llama-20261223-0936-qidao-seamless と同じ） |
| bsc | Kinza Finance（138 万ドル・adapter_unreadable） | 0xcb0620b181140e57d1c0d8b724cde623ca963c8c | 読んでいない | - | 累計 180・7 日 7・取り手 8 | 取り手あり。単位 fb_liq_aavefork_bsc_cb06 がある |
| celo | Moola Market（71 万ドル・no_logs） | - | - | - | - | 単位 fb_liq_moola_celo がある |
| linea | Mendi Finance（72 万ドル・adapter_unreadable） | - | - | - | - | 単位 fb_liq_mendi_linea がある |

結論：
- 新しい取り手・まねる相手は 0。
- **zksync の ZeroLend（借金 約 33.6 万ドル）は、台帳に清算の印が 1 件も無い。理由は全通貨の停止**：14:03 JST に getReservesList()（21 通貨）と getConfiguration(asset) を eth_call で読むと、21 通貨とも active 1・frozen 1・paused 1（60 番目のビット）。Aave v3 は paused の通貨で liquidationCall を取り消すので、だれも清算できない＝**取れない**。値段の係は 21 通貨とも値を返す。先に出した依頼 scout-fable-pc-20261224-1400-zerolend-zksync-liq は要らなくなったので取り下げた。止めが外れたら見直す（fb_liq_aave3_zksync は Aave v3 の Pool 0x78e30497 だけを見ている）。
- 候補の無い残りの行の理由：EVM でない・chainId 不明（tron・solana・sui・near・stellar・provenance ほか）、no_address（Hyperliquid Earn・Alpaca 2.0・TermFinance）、no_contract_on_chain（Euler V1 の 4 チェーン・SMARDEX・JPY DeFi・Beta Finance）、adapter_unreadable（RealT RMM＝notes/fb/2026-12-23-1736-fb_liq_rmm_gnosis で単位あり、Yamato・USDaf・Fuse の 2 行・Phiat・KnightSwap は番地が分からず読んでいない）。
