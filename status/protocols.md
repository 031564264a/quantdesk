# プロトコル調査表（DefiLlama の EVM、12-16 22:00）

- プロトコル×チェーン 11743・チェーン 444・調べた 35（件数 0.3%・TVL 21.4%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,302,014,179 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,213,122,107 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,048,602,664 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,721,779,901 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,100,965,752 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | EigenCloud | Restaking | 2,927,040,537 | （取り手を探す） |
| ethereum | ether.fi Stake | Liquid Staking | 2,691,536,735 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,555,010,790 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,336,691,813 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 992,331,569 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Obol | Staking Pool | 955,762,204 | （取り手を探す） |
| ethereum | Maple | Lending | 858,022,052 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Steakhouse Financial | Risk Curators | 853,669,336 | （取り手を探す） |
| ethereum | Compound V3 | Lending | 841,825,524 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Curve DEX | Dexs | 815,322,562 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 748,882,036 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 727,003,358 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 656,733,164 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ink | Tydro | Lending | 646,310,683 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Morpho Blue | Lending | 631,917,292 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 616,784,457 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 605,483,385 | （取り手を探す） |
| binance | Lista Lending | Lending | 602,576,263 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 585,275,067 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 584,745,770 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 575,561,220 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 557,117,218 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 543,493,223 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 533,357,804 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 482,858,821 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V2 | Dexs | 477,337,621 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 469,404,986 | 償還・引き出しの列の精算・割安な LST の裁定 |
| anubis | RocketSwap Anubis V2 | Dexs | 441,941,068 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 403,402,391 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 403,169,013 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 380,438,474 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | Gauntlet | Risk Curators | 371,140,097 | （取り手を探す） |
| ethereum | Defi Saver Asset Management | CDP Manager | 370,736,367 | （取り手を探す） |
| stable | Morpho Blue | Lending | 340,498,246 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 339,175,560 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1662 | 15 | 53 |
| base | 898 | 8 | 72 |
| binance | 1060 | 0 | 43 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 1 | 34 |
| robinhood-chain | 343 | 0 | 27 |
| monad | 158 | 0 | 7 |
| optimism | 331 | 1 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| polygon | 638 | 2 | 38 |
| stable | 22 | 0 | 0 |
| x-layer | 61 | 0 | 0 |
| anubis | 8 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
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
| linea | 150 | 0 | 6 |
| fraxtal | 30 | 0 | 0 |
