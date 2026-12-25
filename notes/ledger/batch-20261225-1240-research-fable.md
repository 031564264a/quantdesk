# research の単位の結果の仕分け（scout-fable-pc、2026-12-25 12:40 JST）

- 入力：status/runner_ds.scoreboard.json の research: 1 の単位 **132 本**（結果に取引なし 82 本）。拾った取引 366 件のうち、まだ依頼していない **50 件**（base 5・ethereum 18・gnosis 2・linea 2・mantle 1・polygon 19・scroll 3）。
- 読み方：tools/rpc_quick.py <chain> --tx（公開 RPC の受領書。50 件とも status 1 で読めた）。同じ取引の依頼 scout-fable-20261225-1240-research-<chain> も出してある（次の回の「依頼済み」の印）。

| チェーン | 単位 | 件数 | 送り主の出入り（受領書） | 判定 |
|---|---|---|---|---|
| base | ds_scout_bundler_profit | 5 | 送り主（bundler）の ERC20 の出入り 0。宛先は EntryPoint 0x5ff137d4…・0x4337084d…・0x00000000…（handleOps 0x1fad948c・0x765e827f） | 増えない（bundler の手数料の払い戻しは native。既出の型） |
| ethereum | ds_scout_bundler_profit・ds_scout_cow_settlement | 18 | bundler 7 件は出入り 0。CoW の settle（0x13d79a0b、宛先 0x9008d19f…）10 件は送り主（solver）の出入り 0 で、決済の契約に USDC 0.55・WETH 0.0625 などが残るだけ。1 件は solver の自前の契約経由 | まねない（solver は名簿と担保が要る。既出） |
| gnosis | ds_scout_bridged_lag_celo_gnosis | 2 | 0xdafa3782… は 0x6c76971f…（wstETH）を 852,489,069 wei 受け取るだけ（ちり）。0x6671df38… は WETH 0.00222 → WXDAI 3.4676 の両替（0x38ed1739） | 増えない・両替 |
| linea | ds_scout_dex_swap_linea | 2 | WETH 0.074／0.055 → USDC 115.42／85.77 の両替 | 両替 |
| mantle | ds_scout_liq_aave_wide | 1 | 送り主 0x4dde0002… → 0x4783a040…（0xa356237d、ログ 35）。送り主にも宛先にも ERC20 の残りなし | 増えない（受領書では） |
| polygon | ds_scout_polygon_pool_afd2 | 19 | 全部、0xeb51d9a3… を片側だけ受け取る（0xd286f3cf・0xd9f0f7f5、宛先 0x6652d0f0…・0x8ca97f41…・0x25a4b842…）。宛先からは同じ数の 0x99a57e6c… が出ていく＝預けた分の引き出し・受け取り | 自分の預け入れの引き出し（one_sided）。まねない |
| scroll | ds_scout_forensics_scroll | 3 | 同じ送り主 0xdfcdc02f… の WETH ⇄ USDC の往復の両替（0x2cc4081e）。3 件の差し引きは USDC −12.36＋11.00＋…で、輪の中で増えていない | 両替 |

**受領書でプラスの新しい候補：0。** notes/earners には何も足さない。
