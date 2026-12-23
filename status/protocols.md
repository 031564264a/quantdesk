# プロトコル調査表（DefiLlama の EVM、12-23 09:41）

- プロトコル×チェーン 11782・チェーン 444・調べた 83（件数 0.7%・TVL 26.4%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,047,168,144 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,867,352,051 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,388,667,833 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,966,353,352 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,294,202,644 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,878,027,515 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,594,864,793 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,714,151 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,059,374,416 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,000,072,111 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 916,949,392 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 821,636,811 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 782,512,684 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 727,308,221 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 691,394,655 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,256,838 | （取り手を探す） |
| robinhood-chain | Morpho Blue | Lending | 657,903,408 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 607,679,082 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 604,379,127 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 603,850,879 | （取り手を探す） |
| binance | Lista Lending | Lending | 596,145,893 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Steakhouse Financial | Risk Curators | 591,782,249 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 591,373,103 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 580,043,453 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 561,997,043 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 497,053,236 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 494,431,526 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 451,035,975 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 425,087,192 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 416,902,985 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 410,004,474 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 406,085,682 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 399,067,570 | （取り手を探す） |
| stable | Morpho Blue | Lending | 382,221,584 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 376,771,262 | （取り手を探す） |
| arbitrum | Aave V3 | Lending | 350,487,210 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 349,994,264 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 327,843,997 | 償還・引き出しの列の精算・割安な LST の裁定 |
| arbitrum | Spark Savings | Yield | 325,886,365 | harvest の呼び出し報酬（callFee） |
| ethereum | Veda | Onchain Capital Allocator | 325,102,235 | （取り手を探す） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 47 | 54 |
| base | 903 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 4 | 34 |
| robinhood-chain | 347 | 0 | 27 |
| ink | 39 | 0 | 0 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 640 | 4 | 38 |
| x-layer | 62 | 0 | 0 |
| anubis | 9 | 0 | 0 |
| plasma | 66 | 2 | 1 |
| pharos | 18 | 0 | 1 |
| bittensor | 4 | 0 | 0 |
| gnosis | 83 | 0 | 6 |
| flare | 51 | 0 | 1 |
| mantle | 127 | 1 | 5 |
| provenance | 3 | 0 | 0 |
| tempo | 16 | 0 | 2 |
| zklighter | 2 | 0 | 0 |
| cronos | 134 | 0 | 6 |
| morph | 18 | 0 | 0 |
| dydx | 3 | 0 | 0 |
| pulse | 65 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 0 | 0 |
| rsk | 29 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| manta | 63 | 1 | 1 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
