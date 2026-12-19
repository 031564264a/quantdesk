# プロトコル調査表（DefiLlama の EVM、12-19 14:16）

- プロトコル×チェーン 11760・チェーン 444・調べた 72（件数 0.6%・TVL 22.5%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,071,619,426 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,892,893,665 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,753,694,728 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,760,104,170 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,328,736,145 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,071,797,666 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,847,622,738 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,576,763,639 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,285,368 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,211,933,401 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,102,840,311 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,023,859,618 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 956,684,074 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 874,851,215 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 843,769,167 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 826,295,923 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 760,381,819 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 741,550,374 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,967,937 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 655,403,782 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Tydro | Lending | 648,907,637 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 609,912,222 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 606,897,456 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 605,168,107 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 597,240,116 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 594,811,005 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 592,166,396 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 551,942,425 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 534,177,080 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 533,398,848 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 519,236,902 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 467,369,290 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 444,454,375 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 439,460,166 | 償還・割安な LRT の裁定 |
| binance | Lista Liquid Staking | Liquid Staking | 434,894,361 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 427,124,277 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 422,689,084 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 383,362,897 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 350,841,120 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 43 | 54 |
| base | 900 | 10 | 72 |
| binance | 1062 | 0 | 44 |
| ink | 35 | 0 | 0 |
| arbitrum | 967 | 7 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 1 | 8 |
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
| hydradx | 2 | 0 | 0 |
| manta | 63 | 0 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
