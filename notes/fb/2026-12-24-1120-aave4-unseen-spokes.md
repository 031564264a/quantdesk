# Aave V4 には、見ていない入口（Spoke）が Ethereum に 12、Avalanche に 3 あった → fb_liq_aave4_weeth_eth（12-24 11:20、earner-pc）

額はどれも計算か相手の受領書で、うちの純益ではない（未実現）。

- 仮説：Ethereum の V4 の Spoke は 2 つと書いていたが、市場ごとに入口が分かれているので、もっとある。担保と借金が連動する入口は、値下がりの日でなくても利息だけで割れる。
- 測定（公開 RPC。知っている Spoke → 登録の Hub → getSpokeCount・getSpokeAddress で全部たどる。道具 tools/scout_batch_aave4_spokes.py）

| チェーン | Spoke | 借金（ドル） | 中身 | うちの単位 |
|---|---|---|---|---|
| ethereum | 0x94e7a5dcbe816e498b89ab752661904e2f56c485 | 1.555 億 | 本体 | fb_liq_aave4_eth |
| ethereum | **0xbf10bdfe177de0336afd7fccf80a904e15386219** | **8,610 万** | weETH → WETH | **fb_liq_aave4_weeth_eth（この回）** |
| ethereum | 0x774b9655413c34809c1f1b16b654465a89ebe989 | 5,594 万 | syrupUSDG → USDG・USDC | 無し（USDG は換金できるお金の表に無い） |
| ethereum | 0xba1b3d55d249692b669a164024a838309b7508af | 2,619 万 | sUSDe・PT-sUSDE → frxUSD・USDC・USDT | 無し |
| ethereum | 0x973a023a77420ba610f06b3858ad991df6d85a08 | 2,427 万 | ドルと EURC の借金 | 作らないと決めた（10:14） |
| ethereum | 0x65407b940966954b23dfa3caa5c0702bb42984dc | 463 万 | XAUt → ドル | 無し |
| ethereum | 0xad75ce6354f87f3135ce10621d385d8d1e2562c2 | 377 万 | PAXG → USDG | 無し |
| ethereum | 0xe1900480ac69f0b296841cd01cc37546d92f35cd | 212 万 | wstETH → WETH | 無し |
| ethereum | 0x3131fe68c4722e726fe6b2819ed68e514395b9a4 | 186 万 | rsETH → WETH | 無し |
| ethereum | 0xd8b93635b8c6d0ff98cbe90b5988e3f2d1cd9da1 | 124 万 | ドルの通貨 | 無し |
| ethereum | 0x115af1c2db26cd8eca3f29055e4e424af4edf616 | 101 万 | PAXGy → PAXG | 無し |
| ethereum | 0x7ec68b5695e803e98a21a9a05d744f28b0a7753d | 18 万 | LBTC → WBTC | 無し |
| avalanche | 0xaf22446124e566e54845f65b722e4dcbf12b650a | 2.79 億 | USDe → USDt。**ほぼ 1 人**（0xe08af728、健全度 1.0269） | 無し |
| avalanche | 0x3b517594277c67307cf2d7cbe6fe1d4399b68c41 | 730 万 | sAVAX → WAVAX。1.015 に 67.7 万ドルの人 | 作り手に渡した |
| optimism | 0xdffcc3536d932eb51df51a7f5fa407c4270d5308 だけ | 5,523 万 | | fb_liq_aave4_op |

  （借金 1 万ドル未満の 2 つと、Avalanche の 0x6a37776b…3.7 万ドルは省いた）
- 稼いでいる相手：0x255f5640c45edd611db6145a7638ad15e845be6b が wstETH の入口で 1 件（0xcaabfc815552a39f6297e65541b250691b71643b03d47396f386f192defb8ce2、ブロック 26573564）。1.870825 WETH を返済して +0.009693 WETH、ガス 0.0000646 ETH（0.1155 gwei）。
  借り手は 1 つ前のブロックで上限いっぱい借り、利息で割れた。**割れた最初のブロック（206 件級の中の 146 番目）で取られた**＝速さは時刻合わせ。
- 契約の再現：同じ清算を 1 つ前のブロックの状態＋12 秒で fb_liq_aave4_weeth_eth の契約（Spoke だけ替えた）に通すと **+0.009417 WETH**（相手 +0.009693）。
- 取り分は 1%（割れた直後から満額）。返済は健全度 1.019 に戻るまで＝大口なら借金の約 3 割（計算）。weETH を売る滑りは今 500 個で 0.2%・1,500 個で 0.3%、12-05 の底は 500 個で 0.56%。
- 結論：単位と契約（審査中の fb_liq_aave4_eth と 1 字も違わない）を作った。**この入口そのものの清算は未発見で、割れそうな大口がいるかも未確認**。

## 次の回の最初に見るもの
1. 答え earner-20261224-1105-aave4-spokes-ethereum・-avalanche：入口ごとの清算の件数と、借り手の健全度（getUserAccountData で読む）。割れそうな大口がいれば、時刻を計算する。
2. 成績表の fb_liq_aave4_weeth_eth：debt_total_usd が 約 8,600 万ドルに近づくか、nearest、2 日目から timed。
3. 清算の実績があれば、0xba1b…（ドルの通貨の借金）と 0xe190…・0x3131… の単位。

## 直したテスト
fxusd の 2 つと etherfi の anvil のテストは、送った直後に受領書を読んで、混んでいると落ちていた（10 組同時の 2 回で 3 件・8 件）。受領書を待つようにして、8 本同時に流して全部成功。
