# プロトコル調査表（DefiLlama の EVM、12-25 12:20）

- プロトコル×チェーン 11798・チェーン 444・調べた 78（件数 0.7%・TVL 19.5%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,047,614,413 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,286,974,889 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,751,355,310 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,057,298,862 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,365,102,013 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | Morpho Blue | Lending | 3,720,891,754 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | ether.fi Stake | Liquid Staking | 3,076,419,662 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,905,933,922 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,600,892,362 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,736,350 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,215,291,656 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,158,371,299 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,033,627,793 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 956,475,690 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 936,552,539 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 832,937,824 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 831,573,479 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 777,686,295 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,383,425 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 732,887,224 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 674,188,584 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 661,761,232 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 661,669,155 | （取り手を探す） |
| binance | Lista Lending | Lending | 622,200,363 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 606,225,566 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 603,221,214 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 602,831,384 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 564,616,320 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 552,780,871 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 534,157,039 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 522,214,772 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 484,804,612 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 456,032,327 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 445,687,005 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 434,074,349 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 429,798,067 | （取り手を探す） |
| stable | Morpho Blue | Lending | 404,673,163 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 388,396,426 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 376,972,018 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 364,462,615 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 40 | 54 |
| base | 906 | 5 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 7 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 41 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 4 | 11 |
| arc | 78 | 1 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 641 | 3 | 38 |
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
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| katana | 30 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
