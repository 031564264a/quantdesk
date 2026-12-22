# プロトコル調査表（DefiLlama の EVM、12-23 00:45）

- プロトコル×チェーン 11776・チェーン 444・調べた 84（件数 0.7%・TVL 26.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,213,968,733 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,755,084,843 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,429,328,692 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,977,492,094 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,298,747,967 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,899,544,213 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,594,545,779 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,456,937,043 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,071,246,081 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,008,335,720 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 913,681,517 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 831,444,335 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 786,791,842 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 728,998,746 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 697,465,809 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 668,067,802 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 667,226,998 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 613,113,491 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 612,596,964 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 605,517,352 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 601,896,786 | （取り手を探す） |
| binance | Lista Lending | Lending | 593,180,482 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 586,187,345 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 579,220,315 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 562,735,407 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 502,937,324 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 497,109,002 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 449,470,043 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 427,326,440 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 418,846,662 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Kelp | Liquid Restaking | 414,277,316 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 409,468,455 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 403,616,343 | （取り手を探す） |
| stable | Morpho Blue | Lending | 385,379,978 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 379,024,146 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 350,040,527 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 330,688,063 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 329,365,677 | （取り手を探す） |
| arbitrum | Spark Savings | Yield | 325,902,039 | harvest の呼び出し報酬（callFee） |
| arc | Morpho Blue | Lending | 317,289,913 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1665 | 47 | 54 |
| base | 903 | 8 | 72 |
| binance | 1062 | 0 | 43 |
| arbitrum | 967 | 5 | 34 |
| robinhood-chain | 347 | 0 | 27 |
| ink | 38 | 0 | 0 |
| monad | 159 | 0 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 3 | 11 |
| arc | 78 | 0 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 640 | 4 | 38 |
| x-layer | 61 | 0 | 0 |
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
| pulse | 63 | 0 | 2 |
| berachain | 106 | 0 | 2 |
| katana | 30 | 0 | 0 |
| rsk | 29 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 2 | 6 |
| fraxtal | 30 | 0 | 0 |
