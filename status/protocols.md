# プロトコル調査表（DefiLlama の EVM、12-21 23:30）

- プロトコル×チェーン 11764・チェーン 444・調べた 75（件数 0.6%・TVL 25.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,333,556,546 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,981,921,496 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,486,433,218 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,914,227,510 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,341,086,922 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,930,043,306 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,583,969,818 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,267,515 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,073,078,265 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,000,843,135 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 886,102,291 | （取り手を探す） |
| ethereum | Compound V3 | Lending | 879,294,371 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Curve DEX | Dexs | 832,449,080 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 796,380,725 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 727,676,740 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 704,641,302 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 672,772,524 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,965,751 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 612,462,477 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 611,678,274 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 607,178,866 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 606,858,812 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 600,876,481 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 587,937,300 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 539,041,534 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 530,069,705 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 507,937,207 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 503,334,864 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 448,698,476 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 422,510,804 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 418,624,642 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 413,432,166 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 403,887,541 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 388,999,700 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Gauntlet | Risk Curators | 377,667,679 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 349,219,832 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 333,747,307 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 331,711,177 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,561,738 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 44 | 53 |
| base | 901 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| ink | 35 | 0 | 0 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 639 | 2 | 38 |
| x-layer | 61 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 0 | 6 |
| provenance | 3 | 0 | 0 |
| mantle | 127 | 1 | 5 |
| flare | 51 | 0 | 1 |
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
