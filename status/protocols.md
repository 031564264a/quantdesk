# プロトコル調査表（DefiLlama の EVM、12-20 08:15）

- プロトコル×チェーン 11764・チェーン 444・調べた 76（件数 0.7%・TVL 22.5%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,833,819,282 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,274,181,788 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,663,282,716 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,766,157,826 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,349,069,187 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,024,033,981 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,833,995,795 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,579,224,401 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,516,793 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,206,645,616 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,097,933,104 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,012,255,333 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 949,684,931 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 880,033,286 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 842,633,236 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 819,068,858 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 752,876,360 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 729,572,739 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,969,615 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 662,515,313 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Tydro | Lending | 637,930,021 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 614,988,729 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 614,457,897 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 609,600,935 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 604,485,966 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 603,344,625 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 601,424,568 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 544,045,512 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 530,330,381 | （取り手を探す） |
| ethereum | Uniswap V2 | Dexs | 529,372,737 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 523,958,439 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 455,922,836 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 446,013,342 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 432,747,733 | 償還・割安な LRT の裁定 |
| binance | Lista Liquid Staking | Liquid Staking | 431,561,285 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 426,357,970 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 418,657,222 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 381,812,387 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 349,658,610 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 47 | 53 |
| base | 901 | 8 | 72 |
| binance | 1062 | 0 | 43 |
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
| hydradx | 2 | 0 | 0 |
| manta | 63 | 0 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 4 | 6 |
| fraxtal | 30 | 0 | 0 |
