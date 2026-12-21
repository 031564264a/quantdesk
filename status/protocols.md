# プロトコル調査表（DefiLlama の EVM、12-21 13:45）

- プロトコル×チェーン 11764・チェーン 444・調べた 76（件数 0.7%・TVL 21.7%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,670,973,685 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,274,325,151 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,606,461,638 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,841,626,646 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,387,656,621 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,994,324,565 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,818,110,776 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,579,135,564 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,047,588 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,208,710,965 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,105,477,345 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,005,288,875 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 949,046,645 | harvest の呼び出し報酬（callFee） |
| ethereum | Compound V3 | Lending | 897,037,183 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Steakhouse Financial | Risk Curators | 874,836,236 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 838,957,349 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 814,667,544 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 743,603,214 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 720,440,258 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 671,337,420 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,972,145 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 616,977,255 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 612,827,069 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 612,265,789 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 610,060,261 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 606,790,984 | （取り手を探す） |
| binance | Lista Lending | Lending | 596,414,958 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 542,028,921 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 532,373,154 | （取り手を探す） |
| ethereum | Uniswap V2 | Dexs | 520,926,741 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 519,199,761 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 456,028,672 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 447,951,102 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 427,937,730 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 427,327,397 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 422,501,611 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 414,110,396 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 380,208,767 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 355,939,095 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 40 | 53 |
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
| flare | 51 | 0 | 1 |
| mantle | 127 | 1 | 5 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 63 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| rsk | 29 | 0 | 0 |
| katana | 30 | 1 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
