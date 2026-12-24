# Splits の Swapper：割引で売る口に お金は残っているが、値段の係が動かないので だれも取れない（2026-12-25 02:29 JST、scout-pc）

判定：**作らない（取れない）**。まねる相手も見つかっていない。

- 仕組み：受け取った通貨を、だれでも `flash()`（0x92987f85）で買える契約。値段は Uniswap v3 の平均値、割引は契約ごとに 0.1〜50%。元手なしの形にできる（先に受け取ってから払う）。
- 見つけ方：ログを読まず、工場 0xa244bbe019cf1ba177ee5a532250be2663fb55ca の作成の番号（nonce）から番地を計算し、残高を Multicall3 で読んだ（道具 tools/scout_batch_swapper.py。読めなかった残高は 0 件）。

| チェーン | 作られた数 | 残高あり | 残っている物（native・WETH の合計／USDC・USDT ほか） |
|---|---|---|---|
| base | 5,935 | 552 | 0.640 ETH／584 ドル |
| ethereum | 160 | 16 | 0.019 ETH／0.25 ドル |
| polygon | 184 | 12 | 0.149 WETH／507 USDC（ほかに POL 少し） |
| optimism | 91 | 6 | 0.0001 ETH／8.8 ドル |
| arbitrum | 52 | 2 | 0.002 ETH／0.01 ドル |

払う側の通貨と同じ物が入っているだけの口も含む。読んだ通貨は native と主な 2〜4 種類だけ。

- なぜ残るか：大きい口は全部、値段の問い合わせ（getQuoteAmounts）が **InvalidPair_PoolNotSet（0x6dafd3c8）で取り消し**になる。
  - base 0x76dbf35a426cedc46369228ad5ad03890192060d：0.551 WETH → FROC（割引 2.5%）
  - base の Emerge（0x69da011296a3a68d33bcfbca078e0be3b7d77b07）を求める 506 個：合計 574 USDC、割引 50%。506 個とも取り消し
  - polygon 0xbfa9480224ee4b21cea6d0873b7dda2aa50633e5：0.149 WETH と 496.5 USDC → USDT（割引 1%）
- 組を足せるのは値段の係の持ち主だけで、主な係（base 0x6b99b2e868b6e3b8b259e296c4c6abffbb1aab94 は 552 個中 547 個、ほか 4 チェーンの係）は **owner が 0**＝これからも足されない。取り出せるのは口の持ち主だけ。
- 値段が出る口に残っているのは 1 個 0〜0.0063 ETH、割引 0.1〜1% なので 1 回 0.1 ドル未満。
- 流れ（直近 約 14 日に何回取られたか、印 Flash 0xfef23321137ceabaf0fdbe385f16b84e03016c14cce2ee4817c580e77397a14d）は**未確認**。公開ノードで読めた分（base 6 万ブロック・ethereum 2.7 万ブロック）は 0 件。依頼 scout-pc-20261225-0228-swapper-flash-base・-ethereum の答え待ち。
