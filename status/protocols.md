# プロトコル調査表（DefiLlama の EVM、12-24 02:01）

- プロトコル×チェーン 11787・チェーン 444・調べた 82（件数 0.7%・TVL 26.6%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,613,095,561 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,116,492,910 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,584,689,282 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,007,080,274 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,373,178,222 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,993,443,502 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,599,711,498 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,379,518 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,101,855,923 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,016,119,268 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 948,468,296 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 824,904,014 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 811,186,573 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 716,198,339 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | Venus Core Pool | Lending | 714,293,155 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,368,592 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 660,951,658 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 630,874,394 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 630,490,410 | （取り手を探す） |
| binance | Lista Lending | Lending | 603,294,567 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 601,113,524 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 597,362,018 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 594,706,835 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 562,029,561 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 546,603,934 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 516,979,394 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 511,019,151 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 452,403,305 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 432,692,028 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 424,376,629 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 420,832,304 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 415,320,480 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 405,112,524 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| stable | Morpho Blue | Lending | 393,914,390 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 382,001,910 | （取り手を探す） |
| arbitrum | Aave V3 | Lending | 361,449,806 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 356,126,454 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 340,193,950 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 335,923,735 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,559,078 | harvest の呼び出し報酬（callFee） |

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
| polygon | 640 | 7 | 38 |
| x-layer | 62 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 4 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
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
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
