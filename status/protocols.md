# プロトコル調査表（DefiLlama の EVM、12-17 04:30）

- プロトコル×チェーン 11744・チェーン 444・調べた 52（件数 0.4%・TVL 22.3%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,210,026,428 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 6,859,591,120 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 4,861,378,263 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,728,177,624 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,192,759,718 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | EigenCloud | Restaking | 2,790,504,872 | （取り手を探す） |
| ethereum | ether.fi Stake | Liquid Staking | 2,588,274,061 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,547,326,525 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,315,392 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 984,221,014 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Obol | Staking Pool | 916,821,102 | （取り手を探す） |
| base | Steakhouse Financial | Risk Curators | 857,287,328 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 809,381,141 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Maple | Lending | 729,321,003 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Concrete | Onchain Capital Allocator | 727,330,744 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 681,313,573 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Tydro | Lending | 645,789,130 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 629,548,552 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 629,189,575 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 616,781,344 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 603,178,218 | （取り手を探す） |
| binance | Lista Lending | Lending | 597,071,889 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 577,912,515 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 573,196,761 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 571,985,678 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 552,006,716 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 541,053,187 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 533,552,077 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 476,499,792 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V2 | Dexs | 472,257,052 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 454,543,249 | 償還・引き出しの列の精算・割安な LST の裁定 |
| anubis | RocketSwap Anubis V2 | Dexs | 442,175,330 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 399,952,480 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 392,467,090 | 償還・割安な LRT の裁定 |
| binance | Gauntlet | Risk Curators | 366,703,576 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 366,358,687 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 361,659,032 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 338,003,704 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Pendle V2 | Yield | 332,400,739 | harvest の呼び出し報酬（callFee） |
| stable | Morpho Blue | Lending | 331,089,736 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1662 | 22 | 53 |
| base | 898 | 8 | 72 |
| binance | 1060 | 0 | 43 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 5 | 34 |
| robinhood-chain | 343 | 0 | 27 |
| monad | 159 | 0 | 7 |
| avalanche | 497 | 3 | 11 |
| optimism | 331 | 1 | 8 |
| arc | 78 | 0 | 2 |
| polygon | 638 | 2 | 38 |
| stable | 22 | 0 | 0 |
| x-layer | 61 | 0 | 0 |
| anubis | 8 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
| mantle | 127 | 1 | 5 |
| flare | 51 | 0 | 1 |
| provenance | 3 | 0 | 0 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 63 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 0 | 0 |
| rsk | 29 | 0 | 0 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| rise | 8 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| manta | 63 | 0 | 1 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 3 | 6 |
| fraxtal | 30 | 0 | 0 |
