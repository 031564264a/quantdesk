# プロトコル調査表（DefiLlama の EVM、12-18 16:30）

- プロトコル×チェーン 11754・チェーン 444・調べた 70（件数 0.6%・TVL 26.7%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 13,780,644,986 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 7,428,888,719 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,250,885,472 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 4,714,401,331 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,217,936,514 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 2,799,875,424 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Sentora Curator | Risk Curators | 1,560,106,996 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,336,663,624 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,007,215,391 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 991,891,811 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Steakhouse Financial | Risk Curators | 866,170,907 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 826,499,771 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Concrete | Onchain Capital Allocator | 770,699,021 | （取り手を探す） |
| binance | Venus Core Pool | Lending | 732,318,275 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Rocket Pool | Liquid Staking | 678,863,539 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Grove Finance | Onchain Capital Allocator | 666,866,814 | （取り手を探す） |
| ink | Tydro | Lending | 646,349,562 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| robinhood-chain | Morpho Blue | Lending | 644,070,121 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Lista Lending | Lending | 607,861,069 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Steakhouse Financial | Risk Curators | 604,975,517 | （取り手を探す） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 587,728,078 | （取り手を探す） |
| ethereum | Uniswap V3 | Dexs | 582,352,299 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ink | Sentora Curator | Risk Curators | 580,689,634 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 580,086,379 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 545,857,549 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| base | Gauntlet | Risk Curators | 532,367,355 | （取り手を探す） |
| ethereum | Uniswap V2 | Dexs | 497,284,675 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 487,378,987 | 償還・引き出しの列の精算・割安な LST の裁定 |
| binance | PancakeSwap AMM V3 | Dexs | 478,828,360 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 445,127,898 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 410,321,745 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 400,256,823 | 償還・割安な LRT の裁定 |
| ethereum | Liquid Collective | Liquid Staking | 395,151,316 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 391,189,729 | （取り手を探す） |
| binance | Gauntlet | Risk Curators | 373,116,497 | （取り手を探す） |
| stable | Morpho Blue | Lending | 372,548,814 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Fluid Lending | Lending | 341,215,234 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | mETH Protocol | Liquid Staking | 328,086,324 | 償還・引き出しの列の精算・割安な LST の裁定 |
| arbitrum | Spark Savings | Yield | 326,478,502 | harvest の呼び出し報酬（callFee） |
| ethereum | Veda | Onchain Capital Allocator | 321,973,837 | （取り手を探す） |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1664 | 37 | 54 |
| base | 898 | 10 | 72 |
| binance | 1061 | 0 | 44 |
| ink | 34 | 0 | 0 |
| arbitrum | 966 | 9 | 34 |
| robinhood-chain | 344 | 0 | 27 |
| monad | 159 | 0 | 7 |
| avalanche | 497 | 3 | 11 |
| optimism | 332 | 6 | 8 |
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
| katana | 30 | 1 | 0 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| rise | 8 | 0 | 0 |
| bsquared | 23 | 0 | 0 |
| manta | 63 | 0 | 1 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
