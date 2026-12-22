# プロトコル調査表（DefiLlama の EVM、12-22 10:00）

- プロトコル×チェーン 11775・チェーン 444・調べた 70（件数 0.6%・TVL 25.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,272,758,289 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,932,159,501 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,464,087,510 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,933,913,658 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,313,611,447 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,919,232,925 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,588,136,097 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,341,857 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,067,357,134 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 998,196,219 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 922,836,228 | （取り手を探す） |
| ethereum | Compound V3 | Lending | 876,090,203 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Curve DEX | Dexs | 831,109,722 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 789,255,666 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 724,527,799 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 701,676,343 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 668,074,281 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 664,036,237 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 610,200,204 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 607,147,883 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 606,945,393 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 600,159,834 | （取り手を探す） |
| binance | Lista Lending | Lending | 591,329,082 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 589,766,476 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 571,641,921 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 532,108,695 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 505,043,932 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 500,072,219 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 449,238,074 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 425,002,410 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 415,550,548 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 411,773,018 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 406,016,684 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Defi Saver Asset Management | CDP Manager | 400,671,334 | （取り手を探す） |
| stable | Morpho Blue | Lending | 386,496,920 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 376,968,877 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 349,775,536 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 331,825,693 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 330,018,882 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,881,471 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1665 | 40 | 54 |
| base | 903 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 347 | 0 | 27 |
| ink | 37 | 0 | 0 |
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
| rsk | 29 | 0 | 0 |
| katana | 30 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
