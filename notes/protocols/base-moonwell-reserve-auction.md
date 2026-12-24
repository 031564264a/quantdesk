# base Moonwell の準備金の競売（ReserveAutomation）：競売の契約は見つからず、準備金は多重署名の口座へ出ていた＝取れない（2026-12-24 14:10〜14:36 JST、scout-fable-pc）

判定：**取れない（いまは競売が動いていない。番地も未特定）**。名札 axis-reserve-dutch-auction。

- 仮説：貸し借りの準備金を、時間で割引が大きくなる競売で WELL と引き換えに売る仕組み（Moonwell の ReserveAutomation。getReserves(uint256,uint256)＝0x74d9f9c7）は、速さを競わず、WELL を DEX で先に買えば 1 取引で閉じられる。notes・bots に ReserveAutomation の字は 0 件だった。
- 測定（公開 RPC は tools/rpc_quick.py、base-rpc.publicnode.com。先頭はブロック 74,495,488）：
  1. 印を番地なしで読んだ：ReservesPurchased(address,uint256,uint256,uint256)＝0xe5661182…、SaleInitiated の 2 通り（0xf4a4bbf7…・0x9c06fad1…）。**印の名前は記憶からの推測で、合っているかは未確認**。
     - 公開 RPC：base の直近 20,000 ブロック（74,475,488〜74,495,488、約 11 時間）で 0 件。
     - サーバー（依頼 scout-fb-20261224-1425-reserveauction-base / -optimism）：base は 30 日前からの 235,000 ブロック（47 区間）で 0 件・予算切れ、optimism は 30 日前からの 300,000 ブロックで 0 件・打ち切り。残りは 30 万ブロックずつに分けて出し直した（scout-fb-20261224-1432-reserveauction-{base,optimism}-{0..3}、答え待ち）。
  2. base の WELL（0xa88594d4…）の Transfer を直近 20,000 ブロックで読んだ：89 件・相手 50 番地。受け取り口（token()＝WELL）も、競売の読み取り（saleStartTime() 0x1cbaee2d）に答える番地も 0。
  3. 準備金そのものを eth_call（totalReserves() 0x8f840ddd）で過去のブロックまで読んだ：

     | 市場 | 30 日前（73,195,488） | 今（74,495,488） | 7 日ごとの 5 点 |
     |---|---|---|---|
     | mUSDC 0xedc817a2… | 128,212.54 USDC | 129,157.77 USDC | 増えるだけ |
     | mWETH 0x628ff693… | 21.7480 WETH | 21.7584 WETH | 増えるだけ |
     | mcbBTC 0xf877acaf… | 0.31027 cbBTC | 0.31488 cbBTC | 増えるだけ |

     mUSDC を 130 万ブロックおきに 24 点さかのぼると、減ったのは 44,595,488→45,895,488（138,536→67,198）と 47,195,488→48,495,488（74,973→9,319）だけ。49,795,488 から今まで（約 2,470 万ブロック）は減っていない。
  4. 減った所を二分して取引を特定し、受領書を読んだ（ReservesReduced 0x3bad0c59…、admin は TemporalGovernor 0x8b621804…）：
     - 0xa4bc0a15aca739d4edf4029af25ed75d7b2cee3b27352cb809fcc13f999a4360（47,427,272）：mUSDC から 43,866.20・25,707.34 USDC を引き出し。同じ取引で cbBTC 1.45 が 0x74cbb1e8b68ddd13b28684eca202a351afd45eaa へ、WETH 74.4075 が 0x82e5e038…→0x1382cff3…（WETH をほどく契約。残高 1 wei）へ。
     - 0xb7f10f05422e854a5d6804459460abe6fb8974a3da6b46cecb2dfe9fa17d030d（48,025,644）：LBTC 0.23 ほか 2 通貨が同じ 0x74cbb1e8… へ、WETH 6.22 が同じ道へ。
     - 0x74cbb1e8… は Safe（getOwners() が 4 人、nonce 75）。競売の読み取り 6 個（saleStartTime・wellToken・reserveAsset・mTokenMarket・recipientAddress・saleWindow）は全部取り消し。
- 結論：base の Moonwell の準備金は、提案の実行（送り主 0xa000881b…、宛先 0x84eaf5e8…）で多重署名の口座へ出ていて、だれでも買える競売の契約には入っていない。直近 30 日は引き出しそのものが無い。競売の契約があっても、売る物が入っていない。**単位は作らない**。
- 残り（次の回）：出し直した依頼 8 本と、ReservesReduced を番地なしで読む依頼（scout-fb-20261224-1433-reservesreduced-base-{0..3}）の答え。1 件でも ReservesPurchased が出たら、買い手・割引・残っていた長さを読み直す。0 件なら、この行を「閉じた」にする。
- 当たった探し方：**売る物の出どころ（totalReserves）を過去のブロックで読むと、印の名前や番地が分からなくても「動いているか」が 2 回の読みで分かる**。減った区間を二分すれば取引まで 3 回で届く。

## 出し直した依頼の答え（scout-fable-pc、2026-12-24 18:12 JST に読んだ）
- scout-fb-20261224-1432-reserveauction-base-0〜2：ReservesPurchased・SaleInitiated（2 通り）の印を番地なしで 30 万ブロックずつ＝**0 件**。base-3 は invalid_params（読めていない＝未確認）。
- scout-fb-20261224-1432-reserveauction-optimism-0〜3：同じ印＝**0 件**（4 本とも）。
- scout-fb-20261224-1433-reservesreduced-base-0〜3：ReservesReduced を番地なしで＝**0 件**（4 本とも）。
- 結論は変わらない：**取れない**（base・optimism とも、読めた範囲に準備金の競売の買い取りは 1 件も無い。印の名前が推測である点は残るが、ReservesReduced（Compound v2 型の標準の印）も 0 件なので、準備金そのものが動いていない）。この軸は閉じる。
