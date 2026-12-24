# プロトコル調査表（DefiLlama の EVM、12-24 13:19）

- プロトコル×チェーン 11795・チェーン 444・調べた 87（件数 0.7%・TVL 27.1%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,734,050,725 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,145,335,546 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,632,374,542 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,019,611,842 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,326,082,756 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,028,384,155 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,595,406,958 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,954,239 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,121,085,132 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,018,416,062 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 948,481,296 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 824,262,465 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 812,724,153 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 758,556,736 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 719,349,507 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 717,428,256 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 664,869,144 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 631,671,891 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 631,150,967 | （取り手を探す） |
| binance | Lista Lending | Lending | 607,261,363 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 600,749,889 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 596,944,610 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 596,090,781 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 563,155,462 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 548,197,690 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 522,077,986 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 509,333,771 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 477,706,167 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 453,271,279 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 436,310,903 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 424,139,498 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 417,076,512 | （取り手を探す） |
| stable | Morpho Blue | Lending | 396,144,099 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 383,746,358 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 369,141,046 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 361,000,870 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 343,018,777 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 338,601,609 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,623,885 | harvest の呼び出し報酬（callFee） |
| binance | Binance staked ETH | Liquid Staking | 325,285,183 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 47 | 54 |
| base | 905 | 11 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 3 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 41 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 4 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 641 | 7 | 38 |
| x-layer | 62 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 4 | 0 | 0 |
| provenance | 3 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
| flare | 51 | 0 | 1 |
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
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
