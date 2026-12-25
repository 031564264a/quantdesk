# プロトコル調査表（DefiLlama の EVM、12-25 16:03）

- プロトコル×チェーン 11798・チェーン 444・調べた 77（件数 0.7%・TVL 19.5%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,187,694,980 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,384,362,397 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,804,829,813 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,058,389,092 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,375,052,111 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | Morpho Blue | Lending | 3,764,666,508 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | ether.fi Stake | Liquid Staking | 3,109,953,122 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,919,786,467 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,600,618,657 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,785,948 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,211,931,360 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,169,155,697 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,036,934,092 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 954,556,580 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 937,284,068 | （取り手を探す） |
| ethereum | Concrete | Onchain Capital Allocator | 837,475,152 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 835,227,770 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Venus Core Pool | Lending | 781,010,795 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,380,879 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 738,086,614 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 676,099,158 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 665,703,941 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 664,452,340 | （取り手を探す） |
| binance | Lista Lending | Lending | 623,830,071 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 606,225,566 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 604,764,801 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 602,695,704 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 564,798,289 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 552,780,871 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 538,629,398 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 523,519,319 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 485,774,177 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 455,954,904 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 449,265,039 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 436,856,569 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 433,109,294 | （取り手を探す） |
| stable | Morpho Blue | Lending | 406,062,785 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 390,647,780 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 380,508,712 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 365,239,457 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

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
| katana | 30 | 1 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
