# プロトコル調査表（DefiLlama の EVM、12-20 20:00）

- プロトコル×チェーン 11764・チェーン 444・調べた 83（件数 0.7%・TVL 22.4%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,949,738,171 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,211,932,442 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,674,615,428 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,767,652,834 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,352,114,545 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,047,074,989 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,827,120,631 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,579,615,394 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,277,775 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,207,370,541 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,106,444,532 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,012,344,422 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 951,425,347 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 880,674,858 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 843,568,822 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 818,428,585 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 745,952,340 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 730,234,388 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 668,898,811 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,968,066 | （取り手を探す） |
| ink | Tydro | Lending | 639,134,776 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Steakhouse Financial | Risk Curators | 610,579,068 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 609,650,739 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 609,004,021 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 606,525,717 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 606,342,481 | （取り手を探す） |
| binance | Lista Lending | Lending | 597,396,583 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 542,980,503 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 530,614,635 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 525,613,800 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 523,124,035 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 455,082,265 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 446,369,994 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 433,399,148 | 償還・割安な LRT の裁定 |
| binance | Lista Liquid Staking | Liquid Staking | 432,579,013 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 427,610,703 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 417,727,160 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 381,648,323 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 355,517,791 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 47 | 53 |
| base | 901 | 10 | 72 |
| binance | 1062 | 0 | 43 |
| ink | 35 | 0 | 0 |
| arbitrum | 967 | 7 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 5 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 639 | 2 | 38 |
| x-layer | 61 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 0 | 6 |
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
| linea | 150 | 4 | 6 |
| fraxtal | 30 | 0 | 0 |
