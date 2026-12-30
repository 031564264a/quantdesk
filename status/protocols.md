# プロトコル調査表（DefiLlama の EVM。測ったのは 12-26 00:58 JST まで。**計測は 5 日前から止まっていて、いまの値ではない**）

- プロトコル×チェーン 11799・チェーン 444・調べた 68（件数 0.6%・TVL 21.8%。あいかわさんは 2 日で TVL 98%・件数 43%）

## 次に深掘りする順（TVL の大きい未調査）
| チェーン | プロトコル | 種類 | TVL（ドル） | 確かめること |
|---|---|---|---|---|
| ethereum | Lido Liquid Staking | Liquid Staking | 15,134,860,028 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SSV Network | Staking Pool | 8,618,396,539 | （取り手を探す） |
| ethereum | Binance staked ETH | Liquid Staking | 5,787,680,946 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Ethena USDe | Basis Trading | 5,064,797,917 | （取り手を探す） |
| ethereum | Sky Lending | CDP | 4,376,582,391 | 清算・オークション（Take/Kick）・償還（Redemption） |
| ethereum | ether.fi Stake | Liquid Staking | 3,102,314,421 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | SparkLend | Lending | 2,973,028,050 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Sentora Curator | Risk Curators | 1,601,187,884 | （取り手を探す） |
| ethereum | Falcon Finance | Basis Trading | 1,457,757,637 | （取り手を探す） |
| ethereum | Spark Liquidity Layer | Onchain Capital Allocator | 1,228,596,278 | （取り手を探す） |
| ethereum | Obol | Staking Pool | 1,175,950,555 | （取り手を探す） |
| binance | PancakeSwap AMM | Dexs | 1,034,948,647 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | Spark Savings | Yield | 953,227,319 | harvest の呼び出し報酬（callFee） |
| base | Steakhouse Financial | Risk Curators | 940,838,544 | （取り手を探す） |
| ethereum | Concrete | Onchain Capital Allocator | 838,630,245 | （取り手を探す） |
| ethereum | Curve DEX | Dexs | 834,375,662 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Venus Core Pool | Lending | 775,920,853 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Grove Finance | Onchain Capital Allocator | 767,381,877 | （取り手を探す） |
| ethereum | Rocket Pool | Liquid Staking | 737,336,401 | 償還・引き出しの列の精算・割安な LST の裁定 |
| robinhood-chain | Morpho Blue | Lending | 686,222,607 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ink | Sentora Curator | Risk Curators | 666,106,036 | （取り手を探す） |
| ink | Veda | Onchain Capital Allocator | 663,574,226 | （取り手を探す） |
| binance | Lista Lending | Lending | 626,890,294 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| ethereum | Uniswap V3 | Dexs | 616,037,386 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| robinhood-chain | Steakhouse Financial | Risk Curators | 615,053,459 | （取り手を探す） |
| ethereum | Steakhouse Financial | Risk Curators | 592,431,587 | （取り手を探す） |
| base | Gauntlet | Risk Curators | 567,003,529 | （取り手を探す） |
| ethereum | Uniswap V4 | Dexs | 558,676,535 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| ethereum | StakeWise V3 | Liquid Staking | 540,520,278 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Uniswap V2 | Dexs | 537,826,964 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | PancakeSwap AMM V3 | Dexs | 485,551,162 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| anubis | RocketSwap Anubis V2 | Dexs | 458,039,792 | 裁定（同じペアの他の DEX との価格差）・手数料の回収（collect） |
| binance | Lista Liquid Staking | Liquid Staking | 446,664,888 | 償還・引き出しの列の精算・割安な LST の裁定 |
| ethereum | Kelp | Liquid Restaking | 438,570,201 | 償還・割安な LRT の裁定 |
| ethereum | Defi Saver Asset Management | CDP Manager | 432,515,644 | （取り手を探す） |
| stable | Morpho Blue | Lending | 410,491,558 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| base | Aave V3 | Lending | 393,456,968 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |
| binance | Gauntlet | Risk Curators | 389,290,687 | （取り手を探す） |
| ethereum | Liquid Collective | Liquid Staking | 379,410,730 | 償還・引き出しの列の精算・割安な LST の裁定 |
| arbitrum | Aave V3 | Lending | 369,106,044 | 清算イベント（u_liq_missed の署名で拾えるか）・清算者の数と換金ルート |

## チェーン別（TVL 順）
| チェーン | プロトコル | 調べた | 触らない |
|---|---|---|---|
| ethereum | 1666 | 40 | 54 |
| base | 906 | 3 | 72 |
| binance | 1064 | 0 | 43 |
| arbitrum | 967 | 1 | 34 |
| robinhood-chain | 349 | 0 | 27 |
| ink | 42 | 0 | 0 |
| monad | 159 | 1 | 7 |
| optimism | 332 | 6 | 8 |
| avalanche | 497 | 1 | 11 |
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
| berachain | 106 | 1 | 2 |
| rsk | 29 | 0 | 0 |
| mezo | 12 | 0 | 0 |
| worldchain | 26 | 0 | 3 |
| katana | 30 | 1 | 0 |
| bsquared | 23 | 0 | 0 |
| rise | 8 | 0 | 0 |
| proton | 5 | 0 | 0 |
| hydradx | 2 | 0 | 0 |
| manta | 63 | 1 | 1 |
| plume-mainnet | 39 | 0 | 1 |
| linea | 150 | 1 | 6 |
| fraxtal | 30 | 0 | 0 |
