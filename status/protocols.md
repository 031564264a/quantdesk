# プロトコル調査表（DefiLlama の EVM、12-23 11:19）

- プロトコル×チェーン 11787・チェーン 444・調べた 79（件数 0.7%・TVL 21.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,898,925,068 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,244,888,391 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,624,193,573 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,979,020,053 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,331,745,226 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,042,428,825 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,869,169,670 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,601,531,926 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,573,795 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,236,013,473 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,108,620,044 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,038,678,185 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 954,888,387 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 908,440,958 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 832,890,245 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 817,400,623 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 758,008,084 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 730,761,935 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,367,004 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 657,771,954 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 634,637,101 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 634,121,677 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 606,901,334 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 602,750,752 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 602,411,559 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 591,762,267 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 562,335,277 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 548,340,792 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 520,706,397 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 519,659,549 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 451,387,838 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 437,742,033 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 426,523,753 | 償還・割安な LRT の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 424,179,438 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Liquid Collective | Liquid Staking | 423,809,390 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 417,955,963 | （取り手を探す） |
| stable | Morpho Blue | Lending | 398,767,353 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 384,322,903 | （取り手を探す） |
| base | Aave V3 | Lending | 380,304,450 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| arbitrum | Aave V3 | Lending | 364,422,853 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 43 | 54 |
| base | 904 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 4 | 34 |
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
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
