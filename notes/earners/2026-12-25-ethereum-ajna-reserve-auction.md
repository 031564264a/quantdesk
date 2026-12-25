# Ajna の準備金の競売（takeReserves）：Ethereum の約 11 日で 18 件・取り手 5 者・全員の手残り 約 +0.0015 ETH ＝まねない（2026-12-25 15:33 JST、scout-fable-pc）

## 仮説
Ajna のプールは、溜まった準備金（利息の取り分）を「AJNA で買う競売」にかける（だれでも kickReserveAuction で始められ、値段は 10 億 AJNA から 1 時間ごとに半分になる。払った AJNA は焼かれる）。清算ではなく、台帳（event_ledger）にも印が無い。小さいプールでは安くなるまで残り、勝者に手残りがあるかもしれない。

## 測定（RPC。tools/scout_batch_topicsweep.py ＝番地を絞らない eth_getLogs、tools/rpc_quick.py の受領書と eth_getBalance）
- 印：`ReserveAuction(uint256,uint256,uint256)`（取るたび。残り・値段・焼却の回）と `KickReserveAuction(uint256,uint256,uint256)`（始め）。実際のログで出た（2 引数の形は 0 件）。
- 範囲：Ethereum の 26,595,562〜26,705,561（11 区間 × 10,000 ブロック ≒ 15 日）のうち **読めた 8 区間**（3 区間は公開 RPC が断った＝未確認。依頼 scout-fable-20261225-1535-ajnareserve-ethereum で 30 日ぶんを出した）。
- 出た数：始め 10 件（9 プール）・取り 18 件・取引 28 本。いちばん大きいのは rETH／DAI のプール 0x42d3f9c4df0b98c3974fd539a7ea9d0847f37ef5 の **376.98 DAI**。ほかは 27.7 USDC（0x1c50ce35）・13.5 USDC（0x65374cd7）・8.5 DAI（0xdb30a08e）・3.3・2.4・1.3・1.0・0.001。
- 始めから最初の取りまで：0x42d3 は 26,629,525 → 26,635,750 ＝ 6,225 ブロック（約 20.75 時間。値段 10 億 → 554 AJNA／DAI）。そこから 70 ブロック（14 分）で 10 回に分けて 554 → 471 まで下がりながら取られた（取るたびに AJNA の値段が上がるので、少しずつ）。
- 経路（0x604831f00b995f49fc1bfdb2a68ef7ad2c2c5f71e114a6716a27cfe53616c61b のログ）：ETH 0.028522 → Uniswap v4 で 0x01995a69… 2.3257 → V2 の組 0x151f7c3f… で AJNA 21,818.65 → プールに払って焼却 → DAI 40.7649 → Uniswap v3 で WETH 0.029093 → ETH。AJNA は 1 枚 約 0.00187 DAI。V2 の組の中身は 0x01995a 約 192 枚と AJNA 約 178 万枚（片側 約 3,300 ドル）。
- 手残り（送り主＋宛先の native の残高の前後（ガス込み）＋ WETH の出入り。**ERC20 の差し引きだけだと WETH +0.029 に見えるが、払いが native なので誤り**。native まで読めた 19 本）：

| 取り手（宛先） | 送り主 | 本数（読めた分） | 手残りの合計（ETH） | 1 本あたり |
|---|---|---|---|---|
| 0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68（自分あて） | 同じ | 6（6） | +0.001137（うち始めの取引 0x726b4567… が +0.000768。始めに報酬は無いので中身は未確認） | 取りは +0.00001〜+0.00020 |
| 0x559cedf006cd7753bdc6fcc674611c458c92ce4a | 0xbe866376356ca42c4ae406291199c6e0feda73a0 | 9（8） | +0.000270 | +0.000003〜+0.000072 |
| 0xe08d97e151473a848c3d9ca3f323cb720472d015 | 0xc0ffeeba… | 1（1） | +0.000068 | — |
| 0xd1c6aca7ea7ed44e1873dafa054c28ceb690c7eb | 0x27a89c54…・0x8e895646… | 2（1） | +0.000062 | — |
| 0x0000000000be226afde21672a5e4adc45692e69d | 同じ | 3（2） | −0.000075（利益の出し先は別とみられる。未確認） | — |

- 全員の合計：**約 +0.0015 ETH（ETH 1,480 ドルを流用して 約 2.2 ドル）**。376.98 DAI の競売 1 回で、いちばん多く取った 0x559cedf0 の手残りは 0.00027 ETH（約 0.4 ドル）。
- AJNA の配り（RewardsManager の UpdateExchangeRates・ClaimRewards）：同じ 11 区間（全部読めた）で **0 件**＝競売の後に呼んで AJNA をもらう仕事は動いていない。

- ほかのチェーンの大きさ（15:35、台帳に bucketTake が出たプールの reservesInfo() を eth_call。5 語＝預かり金・競売の残り・始めた時刻・その時の量・利息の合計）：base の 4 プール（0x36e95edb・0x6b2040a7・0xb156f09e・0xebd79bdd）は **2.6 日前に同時に始められ、残り 0**（取り切られた）。その時の量は 2.99（通貨 0x04d5ddf5…）・0.28・0.21・1.09 USDC。arbitrum は 0x71050123 が 6.6 日前に 10.97 USDC、0xe437ab61 が 2.3 日前に 0.28 USDC、どちらも残り 0。base の残り 2 つは 92・102 日前、optimism の 1 つは始めたことが無い。＝**base・arbitrum でも取り手は居て、1 回の量は 0.2〜11 ドル**。

## 結論
- **Ethereum はまねない**：だれでも呼べて元手も要らない（ETH を借りて AJNA を買い、同じ取引で DAI を売れば 1 取引で取り消せる）が、5 者が損益の境目で取り合い、手残りは 1 本 0.00001〜0.0002 ETH。大きさも 15 日で準備金 約 430 ドルぶんだけ。
- base・arbitrum も量が 0.2〜11 ドルで、取り切られている＝まねない。取り手と手残りの数字（ログ）は、公開 RPC が広い範囲を断ったので**未確認**（依頼 scout-fable-20261225-1535-ajnareserve-<chain> の答え待ち。polygon・mode・gnosis・avalanche・bsc・linea・hemi はプールの番地も未確認）。
- 台帳に足す署名：ReserveAuction(uint256,uint256,uint256)・KickReserveAuction(uint256,uint256,uint256)。

証拠の取引：0x604831f00b995f49fc1bfdb2a68ef7ad2c2c5f71e114a6716a27cfe53616c61b、0x41c92bf8b4e1a74e9ba1c6174b1c43d190057a647123efedc5be6da75b2187ec、0x5bb3c0b7c84e734cea3eb1b782e1ca74b5e5844fb02849fd9153d01fb9c4aebd
