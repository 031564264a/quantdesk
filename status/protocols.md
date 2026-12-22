# プロトコル調査表（DefiLlama の EVM、12-22 18:30）

- プロトコル×チェーン 11776・チェーン 444・調べた 72（件数 0.6%・TVL 26.7%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,384,614,074 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,047,758,441 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,404,776,267 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,959,223,914 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,319,972,021 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,936,631,805 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,591,631,876 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,985,051 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,056,985,258 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,004,537,841 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 918,787,511 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 830,379,298 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 791,909,081 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 726,829,273 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 705,947,179 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 668,134,049 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 666,411,134 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 612,560,231 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 611,913,771 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 609,439,268 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 601,479,110 | （取り手を探す） |
| binance | Lista Lending | Lending | 599,603,374 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 592,825,412 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 580,873,000 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 563,837,950 | （取り手を探す） |
| ethereum | Uniswap V2 | Dexs | 503,874,754 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 500,268,196 | 償還・引き出しの列の精算・割安な LST の裁定 |
| anubis | RocketSwap Anubis V2 | Dexs | 449,173,886 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 416,186,143 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 411,643,844 | 償還・割安な LRT の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 407,362,416 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Liquid Collective | Liquid Staking | 407,276,095 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 398,604,322 | （取り手を探す） |
| stable | Morpho Blue | Lending | 391,507,015 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 379,065,427 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 351,758,846 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 328,914,725 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 326,997,752 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,894,278 | harvest の呼び出し報酬（callFee） |
| arc | Morpho Blue | Lending | 317,846,776 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1665 | 41 | 54 |
| base | 903 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 347 | 0 | 27 |
| ink | 38 | 0 | 0 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 640 | 2 | 38 |
| x-layer | 61 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 4 | 0 | 0 |
| gnosis | 83 | 0 | 6 |
| flare | 51 | 0 | 1 |
| mantle | 127 | 1 | 5 |
| provenance | 3 | 0 | 0 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 63 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 0 | 0 |
| rsk | 29 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 2 | 6 |
| fraxtal | 30 | 0 | 0 |
