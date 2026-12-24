# 安い MIM の Cauldron の残り（Ethereum・Blast）：単位は作らない（12-24 13:08、builder-pc）

額はどれも公開 RPC で読んだ状態か相手の受領書。まねた相手と手口は earners/2026-12-24-arbitrum-abracadabra-cheap-mim-liquidation。

- 仮説：fb_liq_abra_weth_arb・fb_liq_abra_wavax_avax と同じ「約 0.015 ドルの MIM を返して担保を丸ごと残す」形が Ethereum にも残っている。
- 測定：番地を記憶から並べた 46 組を読んだ（45 組が契約として答えた。**全部の組ではない**：箱の LogDeploy は公開ノードで広く読めず、依頼 scout-20261224-0946-degenbox-deploy-ethereum の答え待ち）。
- MIM の値段：0x3b3025e0… で 1.1427 MIM → 0.016768 3CRV＝1 枚 約 0.015 ドル。安いのは同じ。

## Ethereum の組（ブロック 約 26,697,600）
| 組 | 箱の実物 | 借金（MIM） | 判定 |
|---|---|---|---|
| WETH 0x390db10e・WBTC 0x5ec47ee6・0x85f60d3e・yvDAI・CRV・S*USDC・S*USDT・LUSD・mAPE・yv/cvx の LP など | **0 か 0 に近い**（帳簿はある。DegenBox は帳簿の 5% が預け先、残りは箱に無い） | 合計 数千万 | 引き出せない |
| ALCX・FTM・wsOHM・FTT・UST 0x59e9082e | ある | 282〜5,754 | 値段の係が失敗＝清算が通らない |
| sSPELL 0xc6d3b82f9774db8f92095b5e4352a8bb8b0dc20d | 48,568,776（組の担保 43,089,049＝係の値段で 約 3,649 ドル） | 25,037 | **借り手を全員読めた**（見えた借金 25,037.19／25,037.19、担保 43,089,049／43,089,049）。担保のある借り手は 3 人・借金 合計 約 12 MIM で全員健全。残りの担保は借金の無い預け主、残りの借金は担保が 100 枚以下の焦げ付き |
| xSUSHI 0x98a84eff6e008c5ed0289655ccdca899bcb6b99f | 110,509 | 7,382 | 依頼 scout-20261224-0957-abra-xsushi-borrowers の 809 人（80 区間のうち 12 区間は読めていない）：担保 8,994／9,074 が見えた。割れて担保のある人 0、担保 1 ドル超の借り手は借金 1.32 MIM の 1 人。見えない担保は 約 80 枚＝約 16 ドル |
| SHIB 0x252dcf1b621cc53bc22c256255d2be5c8c32eae4 | 3.87 億（組の担保 約 1,223 ドル） | 595 | 上限でも借金の分 約 600 ドル。見えた借り手は一部（借金 7.6〜22 MIM の人）、残りは未確認 |
| yvYFI 0xffbf4892・yvWETH 0x6ff9061b・AGLD 0xc1879bf2・xSUSHI 旧 0xbb02a884・UST 旧 0xbc36fde4 | ある（担保 約 316・1,067・761・406・228 ドル） | 1,109・8.4・25・0.9・948 | 取れる額は借金と担保の小さい方まで＝多くて 約 316・9・28・1・228 ドル。借り手は未確認 |

## 過去の本物の清算（26,507,601〜26,697,601 の 19 万ブロック＝約 26 日、12-05 の値下がりを含む。上の 46 組の返済・清算・担保の移動を全部読んだ、読めない区間 0）
| 取引 | 組 | 手に入れた分 | ガス（ETH） |
|---|---|---|---|
| 0xcf5fe17e20878383eea2846bb9cdb0e1a6bfaa611c1dfc3bf4c88ec18f551363 | yvWETH | 0.004885 yvWETH → 0.004764 WETH ＋ 0.00061 yvWETH（約 8 ドル、返した MIM 7.0） | 0.000195 |
| 0x3b3025e091c607e0a34832de495f0868a58e89c2ddf19c9cbdabb13969ffb402 | xSUSHI | 6.485 xSUSHI → 0.000606 WETH（ほかに MIM 0.011） | 0.000415 |
| 0xe947f5c365c2452c8de3bc0ffaea26a0fac90c770e82ad85e37b598ed3232c14 | yvWETH | 0.000123 WETH | 0.000095 |
| 0xc78214d44ea8a1f471755b7ccab3fd85223a4511917e51df6be4612758f7d284 | xSUSHI 旧 | 0.000232 WETH | 0.000205 |
| 0x947a1819288aa9532bc29c754940c6b7ca6a3943564b048ece063192c68828e5・0xb21d01c07e88d22c83aa847959cb251e7e4f06560060fd621fbe4d6953f5c4d9 | xSUSHI 旧・sSPELL | 0.000063・0.000066 WETH | 0.000061・0.000063 |

→ 約 26 日で 6 件。黒字で 1 ドルを超えたのは 1 件（約 8 ドル）で、その組に残る借金は 8.4 MIM しか無い。ほかの 5 件はガスの後に 約 0.004〜0.3 ドル。

## Blast：未確認（読めない）
- tools/rpc_quick.py に公開ノードが無く、中継も「no capacity for lane research」（答え scout-20261224-0312-fcomp2list-blast の 3 件とも、llama_survey も chain_unreachable）。箱の実物・借金・清算のどれも測れていない。証拠の取引が無いので作らない。ノードがつながったら、箱の LogDeploy → tools/scout_batch_bentobox.py boxes の順で見る。

## 結論
**単位は作らない。** Ethereum は担保の実物が大きい組が残っておらず、残る組は借金か割れうる人が小さい。前 → 後：Ethereum の 46 組で「実物があり、値段の係が動き、借り手が割れうる」額の上限 不明 → 多くて 約 1,200 ドル（SHIB 600・yvYFI 316・UST 旧 228・ほか 約 60。全員が一度に割れたとしての天井で、見込みではない）。
見直す条件：依頼 scout-20261224-0946-degenbox-deploy-ethereum の答えに、上に無い番地で「箱の実物あり・値段の係が動く」組が出たとき。

## 使えた調べ方
ログが重い Ethereum でも、`totalCollateralShare()` と `totalBorrow()` を 1 万ブロックおきに過去の状態で読み（756 点・約 3 分）、増えた区間だけ LogBorrow・LogAddCollateral を読めば、借り手を取りこぼし 0 で集められた（22 区間。総借金と一致）。
