# プロトコル調査表（DefiLlama の EVM、12-25 10:50）

- プロトコル×チェーン 11798・チェーン 444・調べた 92（件数 0.8%・TVL 23.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,865,999,133 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,360,505,246 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,681,867,690 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,056,953,176 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,348,734,072 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | Morpho Blue | Lending | 3,687,144,037 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | ether.fi Stake | Liquid Staking | 3,042,649,634 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,599,168,321 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,843,940 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,143,935,017 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,024,886,685 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 935,974,654 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 828,522,944 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 822,932,086 | （取り手を探す） |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,365,742 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 766,976,371 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 724,073,797 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 674,273,708 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Veda | Onchain Capital Allocator | 653,865,325 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 653,807,079 | （取り手を探す） |
| binance | Lista Lending | Lending | 614,168,417 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 604,634,828 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Steakhouse Financial | Risk Curators | 603,179,568 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 602,803,166 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 564,459,477 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 550,748,018 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 528,387,048 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 516,959,490 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 481,531,338 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 455,776,784 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 440,572,232 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 428,872,788 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 424,031,977 | （取り手を探す） |
| stable | Morpho Blue | Lending | 399,375,290 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 386,002,014 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 372,469,737 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Fluid Lending | Lending | 363,483,944 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 346,416,225 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Veda | Onchain Capital Allocator | 337,491,432 | （取り手を探す） |
| binance | Binance staked ETH | Liquid Staking | 328,068,174 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 51 | 54 |
| base | 906 | 9 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 7 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 41 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 4 | 11 |
| arc | 78 | 1 | 2 |
| stable | 22 | 0 | 0 |
| polygon | 641 | 4 | 38 |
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
| berachain | 106 | 0 | 2 |
| rsk | 29 | 0 | 0 |
| katana | 30 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| mezo | 12 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
