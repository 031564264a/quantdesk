# プロトコル調査表（DefiLlama の EVM、12-17 11:15）

- プロトコル×チェーン 11747・チェーン 444・調べた 60（件数 0.5%・TVL 22.6%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,046,973,028 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,011,306,919 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 4,970,957,450 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,717,776,670 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,144,154,179 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | EigenCloud | Restaking | 2,853,279,795 | （取り手を探す） |
| ethereum | ether.fi Stake | Liquid Staking | 2,642,841,480 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,551,987,641 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,163,671 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 994,810,127 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Obol | Staking Pool | 936,943,666 | （取り手を探す） |
| base | Steakhouse Financial | Risk Curators | 859,448,076 | （取り手を探す） |
| ethereum | Maple | Lending | 819,256,273 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Curve DEX | Dexs | 814,231,196 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 740,810,357 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 693,000,542 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,772,398 | （取り手を探す） |
| ink | Tydro | Lending | 645,187,977 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 644,186,770 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 634,666,292 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 604,606,486 | （取り手を探す） |
| binance | Lista Lending | Lending | 600,308,819 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Steakhouse Financial | Risk Curators | 578,243,076 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 574,986,185 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 574,430,292 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 550,994,220 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 535,967,420 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 534,206,340 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 475,663,800 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V2 | Dexs | 465,184,607 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 461,888,481 | 償還・引き出しの列の精算・割安な LST の裁定 |
| anubis | RocketSwap Anubis V2 | Dexs | 442,926,647 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 405,375,608 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 378,473,693 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 374,616,692 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | Gauntlet | Risk Curators | 370,327,413 | （取り手を探す） |
| ethereum | Defi Saver Asset Management | CDP Manager | 368,197,488 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 339,146,511 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| stable | Morpho Blue | Lending | 333,707,647 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Pendle V2 | Yield | 328,266,264 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1662 | 22 | 53 |
| base | 898 | 8 | 72 |
| binance | 1060 | 0 | 43 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 7 | 34 |
| robinhood-chain | 343 | 0 | 27 |
| monad | 159 | 0 | 7 |
| avalanche | 497 | 3 | 11 |
| optimism | 331 | 6 | 8 |
| arc | 78 | 0 | 2 |
| polygon | 639 | 2 | 38 |
| x-layer | 61 | 0 | 0 |
| stable | 22 | 0 | 0 |
| anubis | 9 | 0 | 0 |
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
| linea | 150 | 4 | 6 |
| fraxtal | 30 | 0 | 0 |
