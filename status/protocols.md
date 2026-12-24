# プロトコル調査表（DefiLlama の EVM、12-25 07:37）

- プロトコル×チェーン 11796・チェーン 444・調べた 97（件数 0.8%・TVL 27.2%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,227,351,249 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,372,693,689 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,820,449,994 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,056,299,923 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,394,608,915 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,121,119,041 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,602,128,452 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,807,405 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,170,756,714 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,043,921,382 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 932,717,566 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 834,687,646 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 833,960,537 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 784,545,798 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 742,796,774 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 717,351,355 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 669,575,434 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 651,982,758 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 648,382,559 | （取り手を探す） |
| binance | Lista Lending | Lending | 620,787,496 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 606,635,299 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 603,629,368 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 598,608,332 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 563,099,810 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 551,761,685 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 540,272,269 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 526,865,803 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 484,400,034 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 454,046,028 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 449,850,283 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 438,573,114 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 431,033,689 | （取り手を探す） |
| stable | Morpho Blue | Lending | 406,660,308 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 390,627,560 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 381,554,375 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 364,720,855 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 356,039,215 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 350,538,039 | （取り手を探す） |
| binance | Binance staked ETH | Liquid Staking | 334,398,978 | 償還・引き出しの列の精算・割安な LST の裁定 |
| arbitrum | Spark Savings | Yield | 325,608,152 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 53 | 54 |
| base | 905 | 9 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 7 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 41 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 4 | 11 |
| arc | 78 | 1 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 641 | 4 | 38 |
| x-layer | 62 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 1 | 1 |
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
| rsk | 29 | 0 | 0 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
