# プロトコル調査表（DefiLlama の EVM、12-23 17:04）

- プロトコル×チェーン 11787・チェーン 444・調べた 81（件数 0.7%・TVL 26.5%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,696,868,215 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,075,477,052 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,618,036,261 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,988,695,687 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,329,816,561 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,000,965,741 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,597,619,037 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,624,728 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,102,976,360 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,013,411,972 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 988,985,388 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 825,021,444 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 808,497,684 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 750,552,012 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 720,468,386 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,365,471 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 658,363,875 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 628,669,107 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 628,151,396 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 606,901,334 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 601,937,850 | （取り手を探す） |
| binance | Lista Lending | Lending | 600,828,773 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Steakhouse Financial | Risk Curators | 592,399,240 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 562,423,145 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 548,340,792 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 520,165,049 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 510,178,200 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 451,764,035 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 430,892,318 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 426,727,815 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 420,953,231 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 414,770,388 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 405,425,939 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| stable | Morpho Blue | Lending | 394,758,591 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 382,981,706 | （取り手を探す） |
| arbitrum | Aave V3 | Lending | 361,312,283 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 356,002,543 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 342,132,277 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 336,945,906 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,581,845 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 47 | 54 |
| base | 904 | 10 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 0 | 34 |
| robinhood-chain | 348 | 0 | 27 |
| ink | 39 | 0 | 0 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 640 | 4 | 38 |
| x-layer | 62 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 2 | 1 |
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
| pulse | 67 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| rsk | 29 | 0 | 0 |
| katana | 30 | 0 | 0 |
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
