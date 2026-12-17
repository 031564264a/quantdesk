# プロトコル調査表（DefiLlama の EVM、12-17 20:45）

- プロトコル×チェーン 11750・チェーン 444・調べた 60（件数 0.5%・TVL 22.6%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,485,532,461 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,117,897,150 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,138,038,764 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,718,302,756 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,168,449,327 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | EigenCloud | Restaking | 2,927,828,375 | （取り手を探す） |
| ethereum | ether.fi Stake | Liquid Staking | 2,739,589,931 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,556,617,502 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,043,253 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 998,690,465 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Obol | Staking Pool | 973,758,163 | （取り手を探す） |
| base | Steakhouse Financial | Risk Curators | 863,021,774 | （取り手を探す） |
| ethereum | Maple | Lending | 824,050,616 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Curve DEX | Dexs | 822,892,312 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 759,843,910 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 744,489,217 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,791,167 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 665,792,331 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ink | Tydro | Lending | 645,093,480 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Morpho Blue | Lending | 630,228,403 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Lista Lending | Lending | 609,460,363 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 603,705,972 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 583,560,586 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 583,230,791 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 573,636,483 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 550,220,442 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 541,969,422 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 530,684,707 | （取り手を探す） |
| binance | PancakeSwap AMM V3 | Dexs | 481,872,540 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 477,388,765 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 472,247,096 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 443,243,460 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 412,161,037 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 391,774,971 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 387,181,067 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 384,461,517 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 373,951,648 | （取り手を探す） |
| stable | Morpho Blue | Lending | 362,867,339 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 342,507,666 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| arbitrum | Spark Savings | Yield | 326,654,213 | harvest の呼び出し報酬（callFee） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1663 | 22 | 53 |
| base | 898 | 8 | 72 |
| binance | 1060 | 0 | 43 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 7 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| avalanche | 497 | 3 | 11 |
| optimism | 331 | 6 | 8 |
| arc | 78 | 0 | 2 |
| polygon | 639 | 2 | 38 |
| stable | 22 | 0 | 0 |
| x-layer | 61 | 0 | 0 |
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
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| manta | 63 | 0 | 1 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 4 | 6 |
| fraxtal | 30 | 0 | 0 |
