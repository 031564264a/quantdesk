# プロトコル調査表（DefiLlama の EVM、12-18 18:15）

- プロトコル×チェーン 11754・チェーン 444・調べた 72（件数 0.6%・TVL 26.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,807,807,700 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,428,888,719 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,270,548,444 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,718,014,950 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,223,927,779 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,810,556,976 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,560,363,536 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,336,662,385 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,010,884,441 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 993,546,797 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 867,716,522 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 824,650,511 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 773,667,437 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 732,514,143 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 681,096,210 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,870,943 | （取り手を探す） |
| ink | Tydro | Lending | 646,709,877 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Morpho Blue | Lending | 644,897,736 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Lista Lending | Lending | 607,930,862 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 605,939,027 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 590,489,152 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 581,606,829 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 581,104,072 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 576,059,525 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 544,398,066 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 532,463,650 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 488,798,144 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 488,091,028 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 478,398,386 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 445,070,976 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 409,897,309 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 401,192,503 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 396,450,904 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 391,890,347 | （取り手を探す） |
| stable | Morpho Blue | Lending | 374,225,837 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 373,278,523 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 341,647,508 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| arbitrum | Spark Savings | Yield | 326,705,887 | harvest の呼び出し報酬（callFee） |
| ethereum | Veda | Onchain Capital Allocator | 323,999,366 | （取り手を探す） |
| ethereum | mETH Protocol | Liquid Staking | 321,483,753 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 47 | 54 |
| base | 898 | 10 | 72 |
| binance | 1061 | 0 | 44 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 5 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| avalanche | 497 | 3 | 11 |
| optimism | 332 | 1 | 8 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 639 | 2 | 38 |
| x-layer | 61 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 0 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 3 | 0 | 0 |
| gnosis | 83 | 1 | 6 |
| flare | 51 | 0 | 1 |
| mantle | 127 | 1 | 5 |
| provenance | 3 | 0 | 0 |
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
| manta | 63 | 0 | 1 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
