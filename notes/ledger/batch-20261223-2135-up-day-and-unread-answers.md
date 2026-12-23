# 値上がりの日の清算と、読まれていなかった答え 26 本（2026-12-23 21:35 JST、scout-pc）

## 1. 値上がりの日（12-19 03:00〜15:00 JST、ETH 1,498 → 1,566 ドル。12-17 03:00 の 1,318 からは +19%）
仮説：これまで見たのは値下がりの日だけ。借りた物が値上がりして割れる借り手（ETH 借入・ステーブル担保）は、別の市場・別の相手に出る。
測定：前の回までに依頼で使った清算・競売の印 116 個を、番地を絞らず 36 チェーンに聞いた（tools/scout_batch_crashwin.py）。区間が全部（か 9 割以上）読めたのは ethereum・ink・optimism・flr・gnosis・morph・pls・katana・hdx・megaeth・kava・zksync・xdc・manta・fantom・celo・sonic・scroll。mantle・berachain・linea・frax・abstract は一部。**bsc・avalanche・unichain・soneium・aurora・bob・metis・astr・hemi は読めず、未確認**。base・arbitrum・polygon は聞いていない。
結果：
| チェーン | 件数 | 相手・中身 | 判定 |
|---|---|---|---|
| mantle 0xcfa5ae7c2ce8fadc6426c1ff872ca45378fb7cf3（Aave 型） | 546 | 0x9208b0db がほぼ全部。いちばん多い組（WMNT 借入・WMNT 担保）は 219 人で返済 76.2・担保 83.8 WMNT＝端数の掃除 | 既知（cx_mantle_pool_dust がまねている相手） |
| ethereum Morpho の早期清算（0xa4946ede） | 31 | 30 件は 1 つの取引 0xe7ab246d29956fe87b3deec8e712a97097189301ff34ed7e8404e5dfcf41351f（Safe の execTransaction） | まねない（自分のお金の整理とみられる。中身は未確認） |
| ethereum LlamaLend 0xeda215b7 | 1 | 0x279ad3c7…（+6.556 WETH に見えるが、作り手への払い） | 既知・まねない |
| sonic 0xfd20d69636a6e8f2313a3edafee1327d53c701cb（Silo v2 の清算の口。番地はノートに無かった） | 2 | 0x048a38096728…（ガス 0.085 S、残り +1.13 wS）・0xef796aae…（0.0000968 BTC の返済）。約 125 万ブロックで 2 件だけ | まねない（端数） |
| celo 9・optimism 6・ink 2・linea 3・ほか 1 件ずつ | 24 ほど | 番地は全部ノートにある | 既知 |
結論：読めたチェーンでは、値上がりの日だけに出る新しい市場は無い。サーバーの台帳（7 日）もこの日を含むので、既知の印の分は前から数えられている。

## 2. 読まれていなかった答え：no_logs のプロトコル（依頼 0610-nologs、7 チェーン 26 本）
06:43 と 07:34 の回に「答え待ち」と書いたまま、だれも読んでいなかった。arbitrum・avalanche・berachain・polygon・sonic は全部、optimism は 4 本中 3 本に中身があり、ethereum の 2 本は中身なし（**未確認のまま**）。
90 プロトコル・約 1,050 行（契約と印の組）を見て、誰でも呼べて報酬の出る形は 0。多いのは Uniswap 型のプールの売買、預け入れ・引き出し、Tomb 型（Snake Finance）の締め。

## 3. ふだんの Base で「お金が増えないのに高いガスを払う」宛先
Transfer に出ない報酬を探すため、直近 約 3 日から 180 ブロック（4,539 取引・914 の宛先）を丸ごと読んだ。番地がノートに無く、高いガス（ブロックの中央値の 5 倍以上）を払う上位は、値段の書き込み（0xe844701934d9c6085b292e428f41b911cc0b3872 が 430 件・101 人、0x2cdecb60e56e13c1f98fca13304d1a27653ee282 が 214 件）だった。報酬の口は見つからない（1 時間に 1 回の仕事は、この見本ではほぼ拾えない）。

## 4. Moonwell（Base）の準備金の売り出し
市場の準備金（totalReserves）を、WETH は 1 日おきに 38 日分、USDC・cbBTC・cbETH は 3 日おきに 36 日分並べた。4 つとも一度も減っていない＝売り出しは動いていない。まねない。

## 5. Uniswap v4 の中の残高（ERC-6909）で受け取る相手（21:40）
仮説：利益を PoolManager の中の残高で持つ相手は、ERC20 の Transfer に出ないので見えていない。
測定：PoolManager の Transfer（0x1b3d7edb…）を直近で読み、受け取りの多い番地を並べた（base 18 万・ethereum 1.8 万・arbitrum 24 万・optimism 6 万・polygon 6 万・bsc 1.2 万ブロック。unichain は 12 区間中 11 が読めず未確認）。上位はほぼ全部ノートに無い番地だった。
中を見た 8 個：
- フックの手数料の入れ物とみられるもの：ethereum 0x40e37db475f5e29b544d92b7af416de2400560cc（1.8 万ブロックで +0.917 ETH）・0x322dcec4958c14e021a9f1cd49df11b9457968cc・0x96db997ac2a09176b5940a9c82641ef63b0f28ec、base 0xcb4ddeb5feff09255d9e9fdf1795f19f2890bc01・0xfae34bd1311b37d315bf412cc1a4e441f07f4517。利用者の売買のたびに増える＝作った人の収入で、まねる仕事ではない。
- 自分で売買している口座：ethereum 0x82ccba35ad0c7a62230ef8ff337ac67f4cce0ea5（送り主 0xae8a6ed6 ほかが PoolManager の unlock を直接呼ぶ）。読めた 3 件は受け取り 0.000092・0.000106 ETH・0.527 USDC に対しガス 0.000084〜0.000097 ETH＝残りは 1 件 0.02 ドルほどから 0.4 ドルほど（受け取りの側だけの数字。払いは未確認）。base 0x78b8fd43fdbe7b786badf54fe394f3eae2445b96（自分の契約で同じ組を往復）は中身を読んでいない。
結論：見えていない置き場は本当にあるが、中身を見た範囲で元手なし・だれでも取れる利益は無い。
