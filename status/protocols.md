# プロトコル調査表（DefiLlama の EVM、12-18 03:45）

- プロトコル×チェーン 11754・チェーン 444・調べた 53（件数 0.4%・TVL 22.1%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 14,154,306,836 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,500,912,582 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,498,986,129 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,713,521,323 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,260,304,223 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | EigenCloud | Restaking | 3,073,223,285 | （取り手を探す） |
| ethereum | ether.fi Stake | Liquid Staking | 2,875,605,351 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,559,372,635 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,337,324,993 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,027,254,477 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,010,098,783 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 863,802,195 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 836,688,766 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Maple | Lending | 830,752,606 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Concrete | Onchain Capital Allocator | 787,915,262 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 746,464,842 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 712,474,162 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,838,567 | （取り手を探す） |
| ink | Tydro | Lending | 646,033,650 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Morpho Blue | Lending | 635,704,689 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Lista Lending | Lending | 617,031,820 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 609,519,950 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 590,500,040 | （取り手を探す） |
| ink | Sentora Curator | Risk Curators | 587,358,174 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 583,701,372 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 569,173,597 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Uniswap V4 | Dexs | 546,911,594 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 530,988,416 | （取り手を探す） |
| ethereum | StakeWise V3 | Liquid Staking | 510,951,903 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 494,121,537 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 483,952,695 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 445,033,429 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 422,573,871 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 411,029,036 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 406,437,327 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 399,927,583 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 379,031,431 | （取り手を探す） |
| stable | Morpho Blue | Lending | 377,190,454 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Aave V3 | Lending | 365,518,533 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 343,676,883 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 22 | 54 |
| base | 898 | 8 | 72 |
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
| katana | 30 | 0 | 0 |
| rsk | 29 | 0 | 0 |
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
