# プロトコル調査表（DefiLlama の EVM、12-21 02:45）

- プロトコル×チェーン 11764・チェーン 444・調べた 77（件数 0.7%・TVL 21.6%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,902,967,819 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,241,110,997 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,694,204,033 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,808,286,542 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,361,666,337 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,047,313,275 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,834,813,598 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,580,008,021 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,505,918 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,208,050,011 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,112,858,668 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,015,341,847 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 950,803,318 | harvest の呼び出し報酬（callFee） |
| ethereum | Compound V3 | Lending | 903,538,025 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Steakhouse Financial | Risk Curators | 877,906,331 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 841,654,887 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 821,179,062 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 746,049,320 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 734,276,819 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 669,735,337 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,972,960 | （取り手を探す） |
| ink | Tydro | Lending | 641,254,411 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 610,847,178 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 610,827,036 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 610,341,174 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 608,983,219 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 606,525,717 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Lending | Lending | 597,155,477 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V4 | Dexs | 542,980,503 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 530,873,160 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 527,434,450 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 525,253,449 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 457,871,245 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 446,868,454 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 434,510,662 | 償還・割安な LRT の裁定 |
| binance | Lista Liquid Staking | Liquid Staking | 431,919,079 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 429,086,802 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 417,245,482 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 381,910,351 | （取り手を探す） |
| stable | Morpho Blue | Lending | 373,299,072 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 40 | 53 |
| base | 901 | 10 | 72 |
| binance | 1062 | 0 | 43 |
| ink | 35 | 0 | 0 |
| arbitrum | 967 | 7 | 34 |
| robinhood-chain | 344 | 0 | 27 |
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
| worldchain | 26 | 0 | 3 |
| katana | 30 | 1 | 0 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 4 | 6 |
| fraxtal | 30 | 0 | 0 |
