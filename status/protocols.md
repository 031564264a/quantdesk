# プロトコル調査表（DefiLlama の EVM、12-21 20:00）

- プロトコル×チェーン 11764・チェーン 444・調べた 78（件数 0.7%・TVL 26.0%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,508,703,346 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,031,296,740 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,540,938,063 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,842,740,553 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,349,449,344 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,959,180,975 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,578,590,432 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,423,619 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,083,887,767 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,006,139,913 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Compound V3 | Lending | 887,344,151 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Steakhouse Financial | Risk Curators | 879,363,531 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 835,187,790 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 802,833,527 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 731,131,619 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 711,641,545 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 671,171,681 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,972,236 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 612,060,012 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 610,581,106 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 610,152,479 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 607,136,734 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 603,567,160 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 588,058,243 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 539,920,166 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 532,575,704 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 513,335,954 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 507,344,463 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 448,150,526 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 425,454,508 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 421,993,818 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 417,539,398 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 407,086,476 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 393,049,122 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Gauntlet | Risk Curators | 379,210,142 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 355,438,746 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 337,047,673 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 336,037,387 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,589,647 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 44 | 53 |
| base | 901 | 8 | 72 |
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
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
