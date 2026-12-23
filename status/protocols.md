# プロトコル調査表（DefiLlama の EVM、12-23 13:40）

- プロトコル×チェーン 11787・チェーン 444・調べた 81（件数 0.7%・TVL 26.6%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,530,355,451 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,075,477,052 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,596,744,736 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,988,557,236 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,326,260,973 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,968,105,351 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,597,894,323 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,528,460 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,104,221,165 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,017,551,568 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 908,320,334 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 824,081,577 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 810,566,132 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 751,612,245 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 712,670,027 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,364,670 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 657,985,453 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 629,786,569 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 629,477,677 | （取り手を探す） |
| binance | Lista Lending | Lending | 609,899,193 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 606,901,334 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 601,878,705 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 592,053,282 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 562,379,548 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 548,340,792 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V2 | Dexs | 519,659,549 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 514,183,152 | 償還・引き出しの列の精算・割安な LST の裁定 |
| anubis | RocketSwap Anubis V2 | Dexs | 451,673,871 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 434,247,963 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 422,694,722 | 償還・割安な LRT の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 421,938,111 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Liquid Collective | Liquid Staking | 421,740,991 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 413,235,530 | （取り手を探す） |
| stable | Morpho Blue | Lending | 395,147,299 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 381,988,098 | （取り手を探す） |
| arbitrum | Aave V3 | Lending | 361,519,968 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 355,968,497 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 340,835,850 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 334,102,560 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,554,566 | harvest の呼び出し報酬（callFee） |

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
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
