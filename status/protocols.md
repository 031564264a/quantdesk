# プロトコル調査表（DefiLlama の EVM、12-24 09:28）

- プロトコル×チェーン 11794・チェーン 444・調べた 87（件数 0.7%・TVL 27.1%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,596,111,568 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,059,170,732 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,579,533,550 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,006,858,569 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,320,924,039 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,993,651,306 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,596,618,684 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,925,581 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,110,624,425 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,020,033,409 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 948,686,470 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 822,674,548 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 808,165,602 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 753,406,599 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 717,405,876 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 715,003,550 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 664,338,620 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 631,686,941 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 630,357,426 | （取り手を探す） |
| binance | Lista Lending | Lending | 606,621,079 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 600,463,511 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 596,885,311 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 592,895,804 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 563,134,975 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 544,591,439 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 516,912,565 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 509,333,771 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 457,052,784 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 452,835,069 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 435,316,238 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 421,947,578 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 416,551,403 | （取り手を探す） |
| stable | Morpho Blue | Lending | 394,046,876 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 383,027,958 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 365,687,180 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 360,727,952 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 339,809,324 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 336,997,952 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,608,959 | harvest の呼び出し報酬（callFee） |
| binance | Binance staked ETH | Liquid Staking | 321,904,583 | 償還・引き出しの列の精算・割安な LST の裁定 |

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
| polygon | 640 | 6 | 38 |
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
| manta | 63 | 1 | 1 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
