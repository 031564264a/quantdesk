# プロトコル調査表（DefiLlama の EVM、12-19 09:45）

- プロトコル×チェーン 11759・チェーン 444・調べた 72（件数 0.6%・TVL 26.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,476,284,259 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,809,754,134 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,513,216,470 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,759,889,432 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,295,074,640 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,943,338,318 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,564,202,543 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,218,623 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,059,347,996 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,009,602,954 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 873,200,002 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 833,251,319 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 800,469,765 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 742,539,322 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 710,869,997 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,938,356 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 648,730,386 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Tydro | Lending | 647,791,284 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 606,815,590 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 599,260,179 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ink | Veda | Onchain Capital Allocator | 597,588,188 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 596,913,464 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 590,462,526 | （取り手を探す） |
| binance | Lista Lending | Lending | 585,481,516 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 549,105,452 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 533,566,932 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 511,139,692 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 510,268,819 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 462,546,258 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 446,749,090 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 425,299,388 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 421,669,093 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 415,473,943 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 406,206,511 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 378,689,712 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 346,599,538 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 336,187,846 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 335,827,272 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 326,422,910 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 47 | 54 |
| base | 899 | 10 | 72 |
| binance | 1062 | 0 | 44 |
| ink | 35 | 0 | 0 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 1 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 639 | 0 | 38 |
| x-layer | 61 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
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
| rsk | 29 | 0 | 0 |
| katana | 30 | 1 | 0 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
