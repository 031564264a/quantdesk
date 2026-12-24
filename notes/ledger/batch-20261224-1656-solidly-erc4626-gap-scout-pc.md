# 番号で全部読める工場（Solidly 型・Slipstream 型）のプールから、定価で戻せる持ち分と元の通貨の組を全部読む（2026-12-24 16:44〜16:55 JST、scout-pc）

仮説：Curve では見つからなかった「割り引きのまま残る持ち分」（batch-20261224-1125-erc4626-pool-gap-scout-pc）が、Aerodrome・Velodrome・Shadow・Thena などのプールに残っている。
測定：道具 tools/scout_batch_solidlygap.py（状態だけ、公開 RPC）。12 チェーン・**64,569 プール**・組 31 個。

| チェーン | プール | 組 |
|---|---|---|
| base（Aerodrome v2 30,149、Slipstream 3,774・871・6,159） | 40,804（トークンの読めないものを含む） | 26 |
| sonic（Shadow） | 18,434 | 2 |
| fantom 2,274・optimism 870・bsc（Thena）836・linea 475・arbitrum（Ramses）313・ink 211・mode 161・soneium 135・unichain 32・celo 24 | 5,331 | 3 |

計算上 1 枚以上の黒字だった 4 組は、どれも取れない：

| プール | 計算上の残り | 確かめ方 | 判定 |
|---|---|---|---|
| sonic 0xe70a4c4af0fcbef07bd7fb55c9a89a9f5a059572（持ち分 0x67a298e5b65db2b4616e05c3b455e017275f53cb） | 9.36 RZR | プールを from にした redeem が「Only on L1」で取り消し | 取れない |
| sonic 0x45b2d556724786bdd3893fc5aeee02d38635df46（持ち分 0xc326d1505ce0492276f646b03fe460c43a892185） | 3.09 USDC | redeem が「USE_REQUEST_REDEEM」で取り消し。金庫の USDC は 0 | 取れない（待ちつき） |
| base 0x94d4f9c5a6fc256506166cbbb452d08022807296 | 66,812 枚 | 元の通貨は 0xa1524909e0427d463c9a7a2ef1a1c5e4545657e7（mUSDC と名乗る別の契約。本物の USDC ではない）。totalAssets() も取り消し | 触らない（試し用とみられる） |
| base 0xdee52b4b1832eafde3c285c175c20139d6b46ad6（持ち分 0x3bde2832e5ae802df35931d5af87cf666208799b） | 3.30 USDC | paused() ＝ 1、発行は 37 枚だけ | 取れない |

Slipstream 型は値段の開きだけを見た。中身が 1 枚以上あって開いているのは base の 0x5904b467d8ff78675384e121fdb63d5831d3b7fd（19.35 枚、−25%、戻せる量 0）と 0x9f72d698941bc05fcae3d9c6f709bc44c5863e7a（67 USDC、−0.1%）だけ。

結論：**まねる候補 0**。同じ種類のプールは、Curve と合わせて 約 7.2 万個を読んで、その場で戻せて 5 ドルを超える割り引きが無い。
見ていないもの：Uniswap v3・Pancake v3 の工場（番号の一覧が無い）、Balancer、lisk・fraxtal（工場の数が 0 と返った。読めたかは未確認）、optimism の Velodrome の新しい工場 0xf1046053…（数が 0 と返った）。
