# ethereum 0x00acd5005200e7009beb000000e35e1e002b5565 の足あと（何でも清算する相手）＝まねない（新しい仕事は無し）

2026-12-25 16:50 JST、scout-fable-pc。送り主は 0x00ae3b7e535d6e003132bf0000000000005d5e03 と 0x00cf7439ff00f30000540000ac00a4055000c5ab（2 つとも同じ契約を呼ぶ）。
前の回に稼ぎ手が tools/scout_batch_nonce_trail.py で読めなかった相手（notes/fb/2026-12-25-1700-next-fable-pc.md）を、別の読み方で読んだ。

- 仮説：crvUSD の小口の清算・Beefy・Euler・CapyFi を掛け持つ相手なら、台帳に無い仕事（清算以外）も持っている。
- 測定（公開 RPC。tools/rpc_quick.py）：
  - eth_getLogs、印 Transfer・to＝契約・番地なし、5,000 ブロック × 11 区間（ブロック 26,650,977〜26,705,976）。8 区間が読め、3 区間（26,650,977〜26,665,976）は予算切れ＝**読めた範囲は 約 5.3 日**。Transfer 778 本・**409 取引**。
  - 受け取った通貨：WETH 275 本・USDC 81・USDT 65・DAI 18・SUSHI 18・xSUSHI 18・USDS 16 ほか。
  - 出どころ 208 個を Multicall3（token0・getPoolId・coins(0)・name・asset）で分けた：プール 111、プールでないもの 97（うち番地がノートに無い 76）。
    プールでないものの上位は Uniswap v4 の PoolManager 98 本・0x の決済 82・Morpho（無料の借り入れ）29・Balancer の Vault 12 と、古い AMM の持ち分（Mooniswap・OneSwap・Emiswap・Balancer v1・SushiBar）。
  - 出どころごとに最後の 1 取引の受領書を 11 件読んだ：
    | 取引 | 何をしたか | 契約の手残り | ガス |
    |---|---|---|---|
    | 0x593b9ad46c…（ブロック 26,705,255） | USDC/WETH の 2 つの池の輪 | +0.0000285 WETH | 0.0000263 ETH |
    | 0x359f5913dc…（26,705,884） | 同じ形の輪 | +0.0000267 WETH | 0.0000185 ETH |
    | 0xcf6121bf1c…（26,705,499） | BTC 系の通貨の両替の輪（0x3d304749…） | +0.029 USDC | 0.0000167 ETH |
    | 0xf31b44212e…（26,684,258） | gOHM・sUSDS をまたぐ輪（ログ 57 本） | +0.000112 WETH | 0.000103 ETH |
    | 0xd36e866bae…（26,702,059） | OneSwap の古い池 → WETH | +0.02057 WETH（片側。払いは native の可能性＝**手残りは未確認**） | 0.0000462 ETH |
    | 0xb9004cb335…（26,690,161） | DPI（Set の指数トークン）をほどいて部品を売る | +0.02327 WETH と部品の端数（**ETH の支払いを引く前**。同じ形の 4 本は契約の ETH が同じ額だけ減り、手残りは +0.00001〜0.00003 ETH だった。notes/ledger/ethereum-0xd8ef3cac-set-issuance.md） | 0.0000953 ETH |
    | 0x0b98806cb0…（26,682,155） | 0x6aa7a853… から USDT 0.004779 を受け取るだけ（ログ 1 本） | +0.0048 USDT | 0.0000027 ETH |
    残り 4 件は池の輪か通貨の交換（うち 2 件は払いが native とみられ、手残りは未確認）。清算の印のある取引はこの 11 件には無かった。
- 分かったこと：仕事の 9 割以上は池の輪の裁定で、手残りはガスと同じ桁（1 件 0.00001〜0.0001 ETH）。大きく見える 2 件は、古い AMM の池（OneSwap）と Set の DPI の発行 → 池で売る裁定（同じ回に測った：12 者以上・利益の 約 99.6% を ETH で別に払う＝まねない。notes/ledger/ethereum-0xd8ef3cac-set-issuance.md）。
- 結論：**まねない。台帳に無い新しい仕事は出なかった**（速さの取り合いの輪が主）。誰でも呼べるが、元手なし（Morpho・Balancer の無料の借り入れ）で同じ輪を 2 つの送り主が毎ブロック探している。
- 未確認：409 取引の全部の受領書（依頼 scout-fable-20261225-1650-footprint-00acd500-ethereum に出した。清算・harvest の回数と手残りは次の回に tools/scout_batch_classify.py で数える）。読めなかった 3 区間。OneSwap の 1 件の本当の手残り。
