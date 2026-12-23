# fb_liq_morpho_unichain：Unichain の Morpho の清算を、担保を Uniswap v4 で売って返す形で（2026-12-23、builder-fable-pc）

## 仮説
Unichain の Morpho（0x8f5ae9cd…140a）の清算は、Katana と同じ「元手なし・呼び返しの中で担保を売って返す」形でまねられる。売り場は Uniswap v3 型ではなく v4 の PoolManager（0x1f984000…0004）。

## 測定（公開ノード onfinality・drpc、tools/rpc_quick.py。受領書・入力・eth_call）
- まねた相手：契約 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（送り主 0xe15aa18e…、関数 0x9c41f288）。
  - 0x7c0b5014b8fa08044a62244415d2891c248888b426da556ae9751c9ea0605434（ブロック 65,675,670）：返済 1,020.637274 USDC、担保 0.02251966 WBTC、残り +30.572497 USDC、ガス 0.000154 ETH。
  - 0x4c5b9ed7f3e56995b007b58273d1d2009c6a1de0dbbac72c2642663c13342d44（65,676,005）：返済 394.714864 USDC、残り +10.603704 USDC。
- 相手の入力と Swap の印から読んだ道：WBTC → native ETH（番地 0。fee 500・tickSpacing 10・hooks なし、プール id 0x764afe9a…）→ USDC（500・10、id 0x3258f413…）。weETH は ETH（100・1）→ USDC（3000・60）。
  別の相手 0x27c52abe…（0x32ed948a…）は wstETH → USDC を fee 2700（0xa8c）のプールで直に（塵 +0.024 USDC。この単位の道には無い）。
- 市場（idToMarketParams・market、12-23）：

| 市場 id | 借入 / 担保 | lltv | 借入の合計 |
|---|---|---|---|
| 0x2b3053ca… | USDC / WBTC 0x927b51f2…（8 桁） | 0.86 | 17,558 USDC |
| 0x24ad6142… | USDC / WETH | 0.86 | 10,310 USDC |
| 0xae4c2c8f… | USD₮0 / wstETH 0xc02fe731… | 0.86 | 48.9 USD₮0 |
| 0xcafaa993… | USDC / wstETH | 0.86 | 0.46 USDC |
| 0x4fe5a41a… | USDC / weETH 0x7dcc39b4… | 0.86 | 0.00005 USDC |

- 再現（live/Contract.sol のコードを仮の番地に置いた eth_call、相手と同じ借り手・同じ持分・同じ道）：

| 相手の取引 | 相手の残り | 1 つ前のブロックでの自分の契約 | 10〜14 ブロック前 |
|---|---|---|---|
| 0x7c0b5014…（65,675,670） | +30.572497 USDC | +30.483846 USDC（65,675,669） | position is healthy（65,675,660・65,675,650） |
| 0x4c5b9ed7…（65,676,005） | +10.603704 USDC | +10.603704 USDC（65,676,004） | position is healthy（65,675,990） |

  直の道（WBTC → USDC 500・10）は BadRoute、（3000・60）は SwapShort（売って 645.4 ＜ 返済 1,020.6）。ETH を挟む 2 段だけが黒字。
- ガス代：相手は 453,193 ガス・0.000154 ETH（1 ETH = 1,523 ドルで約 0.23 ドル）。純益は約 +30.3・+10.4 ドル。
- テスト：tests/test_fb_liq_morpho_unichain.py 12 件（anvil に Morpho・v4 PoolManager・WETH のまね。2 段の売り・WETH をほどく道・売り切れないときの小分け・SwapShort・NotEnoughProfit・他人の呼び返しの拒否）。スキップ 0。

## 結論
- 前の値：Unichain の Morpho を見る単位 0 本 → 後の値：1 本（paper。live/ 付き・未審査）。過去 2 件の再現の残りは +30.48・+10.60 USDC（相手 +30.57・+10.60）。
- 速さ：2 件とも、割れてから 9 ブロック（約 9 秒）以内に相手が取った（何ブロック目かは未確認。9 ブロック前は健全だった、まで）。この単位は 30 秒おき＋健全度 1.003 未満の人が居る間は 1 秒おき。負ける回が多い見込み。won_race / lost_race で測る。
- 市場が小さい（借入の合計 約 2.8 万ドル）。値下がりの日に 1 件 10〜30 ドルが 2 件ほど。ふだんは機会 0。

## 未確認
- 借り手の全員。SEEDS は 12-05 に清算された 6 人だけ（公開ノードは eth_getLogs を断る）。単位が中継（infura_unichain の paper レーン）で Borrow を新しい側・古い側の両方から読んで覚える。中継がログの幅を断るなら rpc_range が出る。
- 12-05 のほかの Unichain の Morpho の市場（清算が無かった市場）の担保と売り場。Borrow を覚えたら自動で見るが、道は ETH を挟む形と直の形（fee 500・3000・100）だけ。
- USD₮0 の市場の売り場（ETH → USD₮0 のプールがあるか）。
- ガス代の L1 の分（試算は gas × gasPrice だけ）。

## 判定役に頼むこと
- live/ai_live.py の CASH に unichain が無い：USDC 0x078d782b760474a361dda0af3839290b0ef57ad6（symbol USDC・6 桁）、USD₮0 0x9151434b16b9763660705744891fa906f660ecc5（6 桁）、WETH 0x4200000000000000000000000000000000000006（symbol WETH）。NATIVE_CG には unichain がある。
- 契約 MorphoV4Liquidator は新しく書いたもの（Base の MorphoLiquidator の v4 版）。見てほしい所：unlockCallback は manager からだけ・active == 2 の間だけ、hooks は address(0) 固定、receive は空（WETH をほどいた native を同じ取引で PoolManager に払う）、売り切れなければ BadRoute。
- owner のアドレスに Unichain のガス代があるか、live/limits.yaml に unichain があるか（作り手は触らない）。
