# プロトコル調査表（DefiLlama の EVM、12-26 00:24）

- プロトコル×チェーン 11799・チェーン 444・調べた 75（件数 0.6%・TVL 22.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,352,438,059 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,618,396,539 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,871,312,285 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,061,353,138 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,388,235,474 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,147,718,071 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 3,018,163,385 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,600,779,234 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,893,030 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,228,191,552 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,182,728,553 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,037,125,921 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 954,707,846 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 940,894,710 | （取り手を探す） |
| ethereum | Concrete | Onchain Capital Allocator | 850,279,882 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 837,959,357 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Venus Core Pool | Lending | 784,223,474 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,382,241 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 744,702,441 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 686,049,895 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 670,104,327 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 663,361,624 | （取り手を探す） |
| binance | Lista Lending | Lending | 629,860,954 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 616,037,386 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 614,775,479 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 592,687,558 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 567,004,344 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 558,676,535 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 542,724,158 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 537,826,964 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 487,494,408 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 457,958,222 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 449,451,886 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 440,415,165 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 436,974,982 | （取り手を探す） |
| stable | Morpho Blue | Lending | 409,441,161 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 391,408,202 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 384,893,173 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 368,963,058 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 355,739,660 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 40 | 54 |
| base | 906 | 5 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 2 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 42 | 0 | 0 |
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
| berachain | 106 | 1 | 2 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| katana | 30 | 1 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
