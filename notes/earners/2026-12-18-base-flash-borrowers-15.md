# Base：台帳の「フラッシュの借り手」の新顔 16 者（輪 15・借り換え 1）を受領書 1 本ずつで仕分け（2026-12-18 14:28 JST、Fable・作り手）

## 仮説
台帳（wiki status/event_ledger.json 14:11 JST、flash_borrowers 3,041 者のうち上位 400）の Base の借り手で、notes に無い相手の中に「フラッシュ＋清算」（1 取引の額が大きい）が混ざっている。

## 測定（basescan.org の取引ページを web-fetch で読んだ値。**RPC では未確認**＝この作業場から公開 RPC は 403。1 相手 1 本だけ）
| 借り手の契約 | 2 日の回数（24h） | 証拠の取引（block） | 送り主 | selector | 中身 | 残った額（ガス前） | 手数料 |
|---|---|---|---|---|---|---|---|
| 0x0ef741aedaefdb3e7ce9f8f8241ee8f5ba9077c2 | 712（712） | 0xb551ecbb889570c0432dffb5fb7499cbde26a797206aaaf81d73dab43bee1433（71896724） | 0xB74E2d81 | 0x010d0449 | Morpho WETH ×2 回、ALTBC 0x59e6f913（WETH→USDT）→ v3 型 0xa41Bc0AF／0xD4489908（USDT→USDC）→ ALTBC 0x8f905f09／0x66C4aa1f（USDC→WETH） | 0.0000218824 WETH を 0xa2162C84 へ（約 0.03 ドル） | 0.0000095 ETH（0.01 ドル） |
| 0x2f15136b763611cc2abff1dd180094ecc7bf7973 | 397（397） | 0xb4e6996bee06bb4c7dc3e12fa7c33a83b930cdf84bd787d7e227b82a0f1f9f2b（71898474） | 0x8Afb6161 | 0xdb082440 | Morpho WETH 0.0539、ALTBC 0x66C4aa1f → 0x8f905f09 | +0.00000175981 WETH（0.0025 ドル） | 0.0000024 ETH（0.0034 ドル）＝この 1 本は赤字 |
| 0x7d10517455e0783066e1e78eb889af00c1ebe4b1 | 245（43） | 0xa787021e1d0d2282d61c43ede3633f4e58c16fbe05875c67e96ebc26de71d15f（71804717） | 0xf730C512 | 0x119c1912 | Morpho WETH 1.3948、WETH→cbBTC→WETH（0xfAdeF856・0xb6e72302・0x7AeA2E8A ほか） | 約 +0.0000438 WETH（0.06 ドル。ページの丸めた値） | 0.0000122 ETH（0.02 ドル） |
| 0x0241af2b4d0e903f84770ee261a861bc91575dee | 220（27） | 0xbba3f373b2fcb7985671a7c829bec188164274feae65e374fd5838b7a8928287（71868697） | 0xeee5C42a | 0x8dae3cb6 | Morpho WETH 0.1616、WETH→USDC（0x72AB388E）→cbBTC（0xb94b2233）→WETH（0x7C7420DD） | +0.000069435 WETH（0.10 ドル） | 0.0000066 ETH（0.009 ドル） |
| 0xad563b20b359a3d72941bd892c8df474fded1ab1 | 211（7） | 0xd4777dfcd0a9c1bd161cd09f65f79b12e31ddff65e0d0a798a135bf702947dc5（71869971） | 0xBb35edaa | 0x04264200 | Morpho WETH 0.2017、ALTBC 0x59e6f913 → 0x9D526d05（USDT） | +0.000057981 WETH（0.08 ドル） | 0.0000425 ETH（0.06 ドル） |
| 0xed5128d718fb056e77728c78d738cee01bcf1841 | 162（27） | 0xe7c886982b65ec869304083136b3d75ad34c6090c566758aa96475f916ba01df（71797379） | 0xB4Fd05c4 | 0x0604478a | Morpho USDC 37.02、0x7A330003 で TSLAc（株のトークン 0xb2000000…0cD0）を買い Uniswap v4 で売る | +0.006023 USDC | 0.0000028 ETH（0.004 ドル） |
| 0xd5c44a3f4fd3ad920327b587fdaefa2d53761c6f | 125（10） | 0xf7180c94d291cd2ea2902c535e79f58058f0e39792dc110820f9e8feddee3bdf（71892033） | 0x1d917a87 | 0x3948af85 | Morpho WETH 0.5、KyberSwap の集約 0x8F10B468・Uniswap v4・BinSwapped 0xadfBb8ce | +0.00004181 WETH ＋ 0.016609 USDT（計 0.08 ドル。ページが途中で切れた） | 0.0000229 ETH（0.03 ドル） |
| 0xb701cc6df8d02b1b8975a0065e171dc8a4994aa4 | 115（23） | 0x365a34e2346f8b6c56c17fb2f9ae806989fd1636c4ddad94df2786f8e75bc06a（71887217） | 0x49424BC8 | 0x052d4200 | Morpho WETH 0.2353、WETH→USDC→NVDAc（TideFi 0x71Def100）→WETH（v3 型 0xCe56168C） | +0.000007682 WETH（0.01 ドル） | 0.0000053 ETH（0.0075 ドル） |
| 0x4e58df2508e082ca96d345a3861e62ea233ab773 | 108（22） | 0xb5793f7da7ca6e79aef47209738d0b6c3cfb9e2604e5ccee2b394d247f4343b1（71857235） | 0x63100532 | 0x4657849a | Morpho WETH 0.0185、crvUSD→Curve 0xf6C5F01C→USDC→0x72AB388E→WETH | 0.00001022 WETH を 0x36aBAd9f へ（0.01 ドル） | 0.0000081 ETH（0.01 ドル） |
| 0x6b81a931cc60864308bb785c7da59e0f23217e60 | 104（10） | 0xbae23013cb8c1076425e198a671eae5e373fdd89867d2c9839c672970300d052（71808160） | 0x78C04bfC | 0xef1210a6 | Morpho WETH 0.4022、PropAMM 0x114B11ae（PropAMMTrade）→ ALTBC 0x66C4aa1f | 0.0000206228 ETH を 0x5D26ddF4 へ（0.03 ドル） | 0.0000104 ETH（0.01 ドル） |
| 0xf7d14999fd0bc1ae1385a7e119cb4733a4e7cdb1 | 86（19） | 0xde6f44f1e82339f5db3b5db48f8efa837765533e0517ee454e1cc9f3030afcee（71802151） | 0xE6DD0660 | 0x56a83edd | Morpho WETH 0.010779516、WETH→tibbir（0x361FE031）→ pod 0x2dAD8B75 に Bond → v2 型 0x2A6120a1 で金庫の持ち分 0xF0de9962 → 引き出して USDC 15.42 → WETH（0xb4CB8009） | 0.000007073 WETH を送り主へ（0.01 ドル） | 0.0000061 ETH（0.0087 ドル） |
| 0x64ee10d7cf8ba3331c9b1474d90ca99918dc930b | 79（20） | 0x6c5cda18303f6e2fdb76f945a00936c5ae91c413f57ed02a9e40561d5f90ff4d（71802500） | 0x46Bc7836 | 0x301c79a4 | Morpho USDC 121.89、USDC→USDT（0xD4489908）→WETH（ALTBC 0x9D526d05）→USDC（ALTBC 0x8f905f09） | 0.011581 USDC を 0x6c2562F8 へ | 0.0000052 ETH（0.0074 ドル） |
| 0xc5e23ae982fe0728224d99e1335d23105666ca85 | 74（22） | 0xf801834929ec8bceec420d4aff50cfece44c246e1fad9b42965d54040c96fd9b（71890655） | 0x3A23b950 | 0xfe0201d3 | Morpho USDC 217.64、BGCI（0x23418De1）を 0xDA5A63A0 で作る→WETH（0xD38d1AB8）→USDC（ALTBC 0x66C4aa1f） | +0.027186 USDC | 0.0000027 ETH（0.0038 ドル） |
| 0x2658b8d727892b28a7971ac29ac2232174104f5a | 72（23） | 0x3bf6e823c3b377ebeb17a8a77d4556b47348f36fcb97c667749688f9138758c7（71808155） | 0x88888888… | 0x00000000 | Morpho WETH 0.0458、USDC・OUSD（0xB2000000…）を Uniswap v4 と 0xb4CB8009 で回す | 約 +0.000006787 WETH（0.0097 ドル） | 0.0000041 ETH（0.0058 ドル） |
| 0x477a535be86e7307bb429ae91709aa28bfdf1729 | 39（12） | 0x976baddceb2ff28b5af87bceb6be21a2c383d918d26a235452c2209558b81731（71801949） | 0x0E0052A1 | 0x805f7b65 | Balancer v2 で USDC 10.0014、USDC→WETH→SOL（0x311935Cd）→ 0x11111133… 経由で USDC | +0.044116 USDC ＋ 0.000357623 SOL | 0.0000028 ETH（0.004 ドル） |
| 0xb12e82df057bf16ecfa89d7d089dc7e5c1dc057b | 47（8） | 0xb2c1c2ede627bf6c388a2de973bb0755ea6ebe5c10d910ddd0bcd0b0e9ad75b3（71806083） | 0x4E9D4c48 | 0xb8bd1c6b swapDebt | **Aave の Debt Switch V3（利用者の借り換え）**。稼ぎ手ではない | — | — |

- ついでに分かったこと：Base は今 1 ブロック約 0.2 秒（block 71797379＝12-17 23:24:11 UTC、71896724＝12-18 04:55:20 UTC。99,345 ブロック／19,869 秒）。30 秒おきの paper は 1 回の間に約 150 ブロック進む。
- 清算（Liquidate・LiquidationCall・LiquidateBorrow）を含む取引は 16 本中 0。

## 追記 14:31 JST：1 日だけ動いた借り手 5 者（12-17 の値動きの時間帯・12:27〜13:17 UTC）と上位 2 者の契約のページ
| 借り手の契約 | 回数 | 証拠の取引（block） | selector | 中身 | 残った額 | 手数料 |
|---|---|---|---|---|---|---|
| 0xa226e7ba84d1c2f828851c98549856eba33fa058 | 84 | 0xfeb79b653fabfd4ede2fafeaf06a037844ae7e2b5d2995a5ce50b08ce07f0967（71600265） | 0xa5a80c74 | Balancer v2 で USDC 12,000、0x5D2806B9 の Swapped 約 12 本で USDC→WETH→USDC | 1.439249 USDC を 0xAd563b20 へ | 0.0000102 ETH（0.01 ドル） |
| 0x302e3957de014c629f407a3359dc55e8e2fffd99 | 47 | 0xfadbe75d4fe251f548e6691b26ac0a5a5bddccb8775f90989951aac206ab9f6c（71615278） | 0xa5a80c74 | Balancer v2 で USDC 700 → ALTBC 0x66C4aa1f で WETH 0.485155556 → ETH にして 0x7130a552 経由で 0x0000eFC4 に渡し、USDC 700.08628 を受け取る（相手の注文を埋める形・推測） | 0.08628 USDC を 0xAd563b20 へ | 0.0000049 ETH（0.007 ドル） |
| 0xc1eea8de58d30e08c1f6d7b8393ec4273a07572f | 37 | 0xffca57ad712a2518ff1d079c2cca94a4c8bc8b1b0f9658994a0d3d682fa753c6（71612168） | 0xa5a80c74 | 同じ形（USDC 700、ALTBC 0x66C4aa1f、0x0000eFC4） | 0.052502 USDC を 0xAd563b20 へ | 0.0000049 ETH（0.007 ドル） |
| 0x6ea726cb4d413733cf22b23d5bd00b164b231492 | 21 | 0xe6cd042e826e8077e718cb86d5f96b71aac8c12917e8b9c07c44622faa2820e2（71602859） | 0x000000c8 | Balancer v2 で WETH 0.2、プール 0x2EC40480・Aave の Supply・Superfluid の ETHx（0x46fd5cfB）の発行を通る | 0.000176095 ETH を送り主 0xc0fFee8f…（c0ffeefeed.eth）へ（0.25 ドル） | 0.0000485 ETH（0.07 ドル） |
| 0x60cc9b917a0e68f7e98246cd06815f446377db20 | 211 | 0xff28429e0732315169f0283f5aa2a170c6abbee5def26eea884b78dab01d793a（71565274） | 0xf1f6eba4 | Morpho WETH 0.21、TideFi 0x71Def100（WETH→USDC）→ ALTBC 0x66C4aa1f | 0.000053767 WETH を 0xd14C3e5C へ（0.08 ドル） | 0.0000136 ETH（0.02 ドル） |

- 5 者とも清算ではない（清算のイベント 0）。0xa226e7ba・0x302e3957・0xc1eea8de は同じ selector 0xa5a80c74 で、残りを同じ 0xAd563b20（上の表の借り手。契約ページ：取引 12,787・作成 4 日前・送り主 7 人・selector 9 種・直近 25 本が 9 分 17 秒・保有 0.40 ドル）へ送る＝ 1 つの運営者の契約群。
- 0x0241af2b の契約ページ：取引 3,776（作成 7 日前・送り主は 0xeee5C42a の 1 人・selector 1 つ）、直近 25 本が 1 時間 30 分、手数料は 0.00000063〜0.00000529 ETH。台帳のフラッシュは 2 日で 220 回なので、**大半はフラッシュまで行かずに安く終わる取引（機会が無ければ 0.001 ドルで抜ける作り・推測）**。保有 7.69 ドル（引き出し済みかは未確認）。
- Arbitrum の 3 者（0xf81ab175・0xede356e2・0x0bdca859）は arbiscan.io が web-fetch を拒否して読めなかった（未確認）。
- 結論は変わらない：Base のフラッシュの借り手の新顔 21 者のうち、輪・注文埋めが 20、借り換えの窓口が 1、清算 0。最大は 0xa226e7ba の 1.44 ドル（12,000 USDC を回した 1 本）。

## 換金の確認
- 15 者とも受け取りは WETH・USDC（端数の USDT・SOL）で、そのまま換金できる。評価のずれは無い。

## 結論
- 仮説は**否定**。15 者は全部「Morpho（1 者は Balancer）のフラッシュで借りて 2〜4 本のプールを回す輪」で、残る額は 1 取引 0.0025〜0.10 ドル（ガス前）、ガス後は −0.001〜+0.09 ドル。1 者は Aave の借り換えの窓口。フラッシュ＋清算は 0。
- いちばん大きいのは 0x0241af2b（WETH→USDC→cbBTC→WETH、+0.10 ドル、ガス 0.009 ドル）と 0xd5c44a3f（+0.08 ドル）。ただし 1 本だけの値で、平均・失敗の割合は未測定。
- 判定：**まねない（今は）**。理由：(1) 同じ型の fb_arb_cycle_base_8a7c は 331 回で試算プラス 0（sim_revert_swap 246・sim_negative 3・race_lost 1）、fb_arb_cycle_arb_479b は 346 回で機会 0。(2) 0.2 秒ブロックの速さ勝負で、30 秒おきの試算では残っている機会を見られない。(3) 額が 1 取引 10 セント以下。
- 深掘りする条件：u_earner_follow が 0x0241af2b・0xd5c44a3f・0x0ef741ae の受領書を 50 本ずつ読み、ガス後の平均がプラスで失敗（リバート）の割合が 3 割以下なら、その 1 者の固定の輪を単位にする。
- 取れなかった記録：利益が出ない形ではなく、速さと額で採らない。

## 出典
- https://basescan.org/tx/<上の表の 16 本>（12-18 14:24〜14:31 JST に読んだ）
- wiki status/event_ledger.json（flash_borrowers）・runner_ds.scoreboard.json
