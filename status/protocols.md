# プロトコル調査表（DefiLlama の EVM、12-24 19:37）

- プロトコル×チェーン 11796・チェーン 444・調べた 89（件数 0.8%・TVL 27.3%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,084,690,495 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,352,570,432 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,766,109,950 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,044,109,825 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,356,938,950 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,091,457,853 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,600,533,176 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,441,791 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,157,858,210 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,031,528,394 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 949,390,369 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 830,573,203 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 828,807,384 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 774,387,544 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 738,529,641 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 717,346,466 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 669,831,369 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 641,666,493 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 641,516,529 | （取り手を探す） |
| binance | Lista Lending | Lending | 615,815,340 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 601,383,912 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 600,984,602 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 599,246,371 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 561,940,566 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 549,941,204 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 534,612,000 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 517,130,227 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 482,612,654 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 454,180,061 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 444,046,232 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 434,675,061 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 427,463,873 | （取り手を探す） |
| stable | Morpho Blue | Lending | 405,820,649 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 387,795,815 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 377,905,951 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 361,863,369 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 351,136,516 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 345,990,063 | （取り手を探す） |
| binance | Binance staked ETH | Liquid Staking | 333,012,448 | 償還・引き出しの列の精算・割安な LST の裁定 |
| arbitrum | Spark Savings | Yield | 325,596,538 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 53 | 54 |
| base | 905 | 9 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 41 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 1 | 8 |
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
| berachain | 106 | 0 | 2 |
| rsk | 29 | 0 | 0 |
| katana | 30 | 0 | 0 |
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
