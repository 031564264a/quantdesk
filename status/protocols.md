# プロトコル調査表（DefiLlama の EVM、12-21 05:30）

- プロトコル×チェーン 11764・チェーン 444・調べた 76（件数 0.7%・TVL 21.7%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,800,986,196 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,120,119,427 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,689,717,536 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,830,843,905 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,402,239,218 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,038,040,618 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,834,518,301 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,579,829,468 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,454,515 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,208,086,467 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,106,406,269 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,010,827,072 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 950,508,539 | harvest の呼び出し報酬（callFee） |
| ethereum | Compound V3 | Lending | 906,092,743 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Steakhouse Financial | Risk Curators | 878,289,285 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 840,903,301 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 818,710,144 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 745,181,379 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 732,118,901 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 670,447,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,972,580 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 614,644,816 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 614,158,401 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 612,476,008 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 608,431,423 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 606,882,789 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 597,842,510 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 543,164,871 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 531,525,904 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 527,354,020 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 514,328,171 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 457,642,298 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 447,551,480 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 433,917,715 | 償還・割安な LRT の裁定 |
| binance | Lista Liquid Staking | Liquid Staking | 430,563,370 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 428,775,756 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 415,604,453 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 381,495,120 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 358,009,123 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 40 | 53 |
| base | 901 | 10 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 7 | 34 |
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
| gnosis | 83 | 1 | 6 |
| provenance | 3 | 0 | 0 |
| flare | 51 | 0 | 1 |
| mantle | 127 | 1 | 5 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 63 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| rsk | 29 | 0 | 0 |
| katana | 30 | 1 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 2 | 6 |
| fraxtal | 30 | 0 | 0 |
