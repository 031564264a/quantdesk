# プロトコル調査表（DefiLlama の EVM、12-25 15:36）

- プロトコル×チェーン 11798・チェーン 444・調べた 76（件数 0.6%・TVL 19.5%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,086,907,825 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,384,362,397 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,766,310,317 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,058,636,191 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,369,921,361 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | Morpho Blue | Lending | 3,748,474,747 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | ether.fi Stake | Liquid Staking | 3,089,317,271 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,911,016,562 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,600,225,948 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,779,010 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,214,125,434 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,161,394,902 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,033,747,136 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 954,250,918 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 937,388,222 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 833,548,879 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 833,197,404 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 776,987,054 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,380,145 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 734,592,410 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 675,260,398 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 662,265,892 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 661,562,058 | （取り手を探す） |
| binance | Lista Lending | Lending | 622,421,470 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 606,225,566 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 604,301,751 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 602,553,466 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 564,722,487 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 552,780,871 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 535,284,122 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 523,519,319 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 484,937,222 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 455,882,583 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 447,301,986 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 434,295,169 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 430,820,437 | （取り手を探す） |
| stable | Morpho Blue | Lending | 405,055,640 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 389,364,813 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 377,983,745 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 364,435,268 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 40 | 54 |
| base | 906 | 5 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 7 | 34 |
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
| katana | 30 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
