# プロトコル調査表（DefiLlama の EVM、12-22 09:45）

- プロトコル×チェーン 11767・チェーン 444・調べた 70（件数 0.6%・TVL 25.9%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,225,108,820 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,910,618,543 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,438,242,683 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,924,357,329 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,298,288,743 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,905,382,538 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,587,573,714 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,823,121 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,063,874,954 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 997,553,576 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 914,897,347 | （取り手を探す） |
| ethereum | Compound V3 | Lending | 875,421,873 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Curve DEX | Dexs | 830,604,581 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 789,018,651 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 726,085,840 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 699,020,787 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,102,290 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 663,498,531 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 612,776,894 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 608,151,022 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 607,637,002 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 603,067,989 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 593,542,731 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 592,931,246 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 534,373,093 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 531,051,727 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 503,483,246 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 500,366,528 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 448,489,357 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 421,608,371 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 414,855,000 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 409,825,355 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 400,765,285 | （取り手を探す） |
| stable | Morpho Blue | Lending | 388,024,454 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | PancakeSwap AMM V3 | Dexs | 387,417,942 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Gauntlet | Risk Curators | 377,114,919 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 349,092,027 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 331,138,296 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 329,229,707 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,864,175 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 40 | 53 |
| base | 902 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 345 | 0 | 27 |
| ink | 35 | 0 | 0 |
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
