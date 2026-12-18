# プロトコル調査表（DefiLlama の EVM、12-19 02:45）

- プロトコル×チェーン 11754・チェーン 444・調べた 70（件数 0.6%・TVL 26.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,786,709,120 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,472,576,730 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,255,656,219 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,735,673,037 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,237,806,014 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,811,480,363 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,559,332,046 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,543,672 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,009,848,418 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 995,904,514 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 870,966,762 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 822,667,278 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 770,359,104 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 722,223,279 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 679,746,789 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,162,200 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 646,841,207 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Tydro | Lending | 646,480,112 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 606,457,092 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 590,831,569 | （取り手を探す） |
| binance | Lista Lending | Lending | 585,946,307 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 579,555,963 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ink | Veda | Onchain Capital Allocator | 575,536,568 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 574,874,746 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 542,950,018 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 531,979,644 | （取り手を探す） |
| ethereum | Uniswap V2 | Dexs | 489,118,511 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 488,495,540 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 477,879,423 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 445,369,953 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 411,757,328 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 400,945,598 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 398,483,769 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 388,024,751 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 373,903,612 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 342,484,813 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| arbitrum | Spark Savings | Yield | 326,404,039 | harvest の呼び出し報酬（callFee） |
| ethereum | Veda | Onchain Capital Allocator | 322,457,910 | （取り手を探す） |
| ethereum | Ethena USDtb | RWA | 320,688,683 | 償還 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 47 | 54 |
| base | 898 | 8 | 72 |
| binance | 1061 | 0 | 44 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 5 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 1 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 639 | 2 | 38 |
| x-layer | 61 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
| mantle | 127 | 1 | 5 |
| flare | 51 | 0 | 1 |
| provenance | 3 | 0 | 0 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 63 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 1 | 0 |
| rsk | 29 | 0 | 0 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| rise | 8 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| manta | 63 | 0 | 1 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
