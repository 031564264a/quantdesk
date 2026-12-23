# プロトコル調査表（DefiLlama の EVM、12-24 04:04）

- プロトコル×チェーン 11789・チェーン 444・調べた 88（件数 0.8%・TVL 27.1%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,498,812,903 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,924,591,236 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,543,857,298 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,006,581,931 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,316,699,996 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,973,242,316 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,593,069,948 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,674,227 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,103,208,595 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,014,888,220 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 948,834,480 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 820,376,733 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 804,249,836 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 710,239,341 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | Venus Core Pool | Lending | 710,182,043 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,444,804 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 662,308,594 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 629,442,483 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 625,385,227 | （取り手を探す） |
| binance | Lista Lending | Lending | 603,862,652 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 596,219,997 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 595,361,782 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 595,244,146 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 562,327,731 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 547,669,900 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 514,879,212 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 510,925,727 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 455,272,028 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 453,158,127 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 431,446,540 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 418,673,627 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 411,957,109 | （取り手を探す） |
| stable | Morpho Blue | Lending | 388,606,523 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 381,366,148 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 363,360,927 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 360,225,201 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 337,632,561 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 334,094,771 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,571,959 | harvest の呼び出し報酬（callFee） |
| arc | Morpho Blue | Lending | 320,422,889 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 47 | 54 |
| base | 904 | 11 | 72 |
| binance | 1063 | 0 | 43 |
| arbitrum | 967 | 3 | 34 |
| robinhood-chain | 348 | 0 | 27 |
| ink | 40 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 4 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 640 | 6 | 38 |
| x-layer | 62 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 4 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
| flare | 51 | 0 | 1 |
| provenance | 3 | 0 | 0 |
| mantle | 127 | 1 | 5 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 67 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 0 | 0 |
| rsk | 29 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| manta | 63 | 1 | 1 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
