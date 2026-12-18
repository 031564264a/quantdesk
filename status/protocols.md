# プロトコル調査表（DefiLlama の EVM、12-18 09:15）

- プロトコル×チェーン 11754・チェーン 444・調べた 54（件数 0.5%・TVL 22.4%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,242,007,366 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,737,651,389 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,475,172,843 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,709,218,109 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,247,717,809 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | EigenCloud | Restaking | 3,090,532,721 | （取り手を探す） |
| ethereum | ether.fi Stake | Liquid Staking | 2,920,228,539 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,561,427,542 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,336,810,759 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,042,952,248 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,014,074,616 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 865,053,061 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 834,188,595 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Maple | Lending | 826,921,942 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Concrete | Onchain Capital Allocator | 790,785,236 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 744,187,138 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 709,484,532 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,866,414 | （取り手を探す） |
| ink | Tydro | Lending | 646,415,824 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Morpho Blue | Lending | 642,100,297 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Lista Lending | Lending | 619,226,735 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 605,295,674 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 589,761,251 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 589,244,789 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 586,183,057 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 581,453,401 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 548,914,411 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 531,441,378 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 508,860,551 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 508,452,178 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 484,722,756 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 445,063,523 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 422,713,748 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 413,613,719 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 408,739,147 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 403,234,528 | （取り手を探す） |
| stable | Morpho Blue | Lending | 381,802,544 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 378,374,946 | （取り手を探す） |
| ethereum | Fluid Lending | Lending | 342,909,828 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 342,154,329 | 償還・引き出しの列の精算・割安な LST の裁定 |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 22 | 54 |
| base | 898 | 10 | 72 |
| binance | 1061 | 0 | 44 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 7 | 34 |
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
| rsk | 29 | 0 | 0 |
| katana | 30 | 0 | 0 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| manta | 63 | 0 | 1 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
