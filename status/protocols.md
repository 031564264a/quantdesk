# プロトコル調査表（DefiLlama の EVM、12-20 11:30）

- プロトコル×チェーン 11764・チェーン 444・調べた 76（件数 0.7%・TVL 22.3%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,038,275,113 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,217,612,801 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,741,126,995 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,768,096,328 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,361,137,982 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,065,443,224 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,858,616,942 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,580,285,449 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,525,401 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,208,650,009 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,112,978,487 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,019,932,781 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 952,190,692 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 879,865,094 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 845,406,184 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 826,179,579 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 754,558,369 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 739,342,547 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 670,221,230 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,968,702 | （取り手を探す） |
| ink | Tydro | Lending | 639,248,373 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 613,632,266 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 612,803,331 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 611,961,693 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 609,901,433 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 604,866,647 | （取り手を探す） |
| binance | Lista Lending | Lending | 601,026,143 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 544,573,430 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 531,871,996 | 償還・引き出しの列の精算・割安な LST の裁定 |
| base | Gauntlet | Risk Curators | 530,647,434 | （取り手を探す） |
| ethereum | Uniswap V2 | Dexs | 524,466,960 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 456,607,136 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 445,854,131 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 437,207,187 | 償還・割安な LRT の裁定 |
| binance | Lista Liquid Staking | Liquid Staking | 434,895,203 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 432,622,682 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 423,084,128 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 383,302,769 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 358,807,609 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 47 | 53 |
| base | 901 | 10 | 72 |
| binance | 1062 | 0 | 43 |
| ink | 35 | 0 | 0 |
| arbitrum | 967 | 3 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 5 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 639 | 0 | 38 |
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
| katana | 30 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 3 | 6 |
| fraxtal | 30 | 0 | 0 |
