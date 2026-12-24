# keeper らしい関数名の当たり 101 組と、poke() の相手 0xeb4fa333（2026-12-25 00:40 JST、scout-fable-pc）

tools/scout_batch_selectors.py（当たり 874,258 件・辞書 4,530 個）で、ノートに番地の無い契約 101 組が出た。上位 14 件の受領書を tools/rpc_quick.py で読んだ（依頼なし）。

| チェーン | 送り主 | 呼び出し先 | 関数 | 流し見の net | 受領書で見たこと | 判定 |
|---|---|---|---|---|---|---|
| ethereum・arbitrum・base（hyperevm・robinhood にも当たり） | 0xeb4fa333ae0a43199ad8fa3a9cd67efa3620635a | 0x1f68f294…・0x7a69db3a…（ethereum）、0x3ba698ac…・0xda853c0d…（arbitrum）、0x9179fbca…・0xbc8627fa…（base）ほか。どれも 45 バイトの写し（本体 0x3ec5e306401f071d5089f3bba965df32188417…） | poke()（0x18178358） | 15〜498 ドル | Uniswap V3 のプールから流動性を抜いて入れ直す金庫の組み替え（arbitrum 0x62a42a13…、ブロック 534,336,598：Collect・DecreaseLiquidity・IncreaseLiquidity、金庫に ARB 927.58・プールへ USDC 6.26）。送り主の受け取りは 0。「プラス」は金庫がプールから受け取った分 | 運営の係＝まねない（呼んだ人への報酬なし） |
| optimism・base | 0x0331659f…・0x1176dd3d… | 0xbeaf35ec…・0xef948d26… | close(uint256) | 112・18 ドル | 自分の契約の持ち高を閉じて WETH に戻す（0x985f89cb…：WETH 0.0759 をほどく） | 利用者＝まねない |
| optimism | 0x03d9964f… | 0xf5b38093… | harvest(address) | 7.15 ドル | 金庫の収穫。呼んだ人に WETH 1.05e-8、ほかは決まった口座（0x02ae4716… に 0.00188 WETH） | 報酬が端数＝まねない |
| base | 0xc0f339bf… | 0xe97b15e4… | take(uint256) | 0.67 ドル（3 回） | 0x3e117eb3…（コード 22,143 バイト＝Uniswap V3 型のプール。直近 31.2 万ブロックに Swap 2,019 回）から 0x8185eaf4… を 6,883.57 枚、USDC 1.56 で買う。競売ではなく自分の契約からの両替 | 利用者＝まねない |
| base | 0x6b2c918c… | 0x222030e5… | convert(address,uint256,uint256) | 0.95 ドル | USDT 11.85 → WETH 0.00828 の両替 | 利用者 |
| berachain | 0x30818cfc… | 0x393c64d3… | burn(uint256,address) | 1.72 ドル | 持ち分を焼いて中身 2 つを受け取る（LP の引き出し） | 利用者 |
| optimism | 0x3d382e79… | 0x738e079c… | poke(address) | 0.39 ドル | 契約が WBTC 0.00911 を預けて預かり証を受け取る | 運営の係 |
| ethereum | 0x8e886afa… | 0x864af839… | refill(uint256,uint256) | 0.23 ドル | 契約が 0x86537736… を 7.5 枚売って ETH 0.005 に | 自分の契約 |
| bsc | 0x20d3fc67… | 0x71befeed… | harvest(uint256,address) | 35 ドル | 自分の農場の報酬の受け取り | 利用者 |

robinhood の 2 件（0xa4303d69…・0xeb80cf69…）は公開ノードで受領書が返らず未確認。残り 87 組は流し見の net が 1 ドル未満か、送り主 1 者だけの execute()。新しい稼ぎ手 0。
