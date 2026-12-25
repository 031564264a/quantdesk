# プロトコル調査表（DefiLlama の EVM、12-25 20:39）

- プロトコル×チェーン 11798・チェーン 444・調べた 75（件数 0.6%・TVL 22.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,371,262,307 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,423,962,587 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,874,861,406 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,058,541,751 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,378,099,302 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,147,799,383 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 3,001,265,605 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,600,534,438 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,458,199,890 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,230,657,855 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,183,273,791 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,043,500,502 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 954,760,209 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 933,998,055 | （取り手を探す） |
| ethereum | Concrete | Onchain Capital Allocator | 846,976,209 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 838,408,206 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Venus Core Pool | Lending | 787,284,133 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,380,561 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 745,152,604 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 684,550,142 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 670,508,839 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 667,489,078 | （取り手を探す） |
| binance | Lista Lending | Lending | 628,582,535 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Steakhouse Financial | Risk Curators | 613,159,659 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 610,841,629 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 594,006,669 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 568,100,013 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 554,807,258 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 545,475,996 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 526,448,931 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 487,490,714 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 456,733,075 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 452,037,782 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 442,428,408 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 438,792,828 | （取り手を探す） |
| stable | Morpho Blue | Lending | 411,199,806 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 391,927,917 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 385,099,308 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 367,709,704 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 357,600,588 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 40 | 54 |
| base | 906 | 5 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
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
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| katana | 30 | 1 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
