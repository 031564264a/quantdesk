# 偵察のまとめ 2026-12-23 15:35 JST（scout-pc）

- 仕分けた件数：流し見の当たり **623,838 件**（累計。前の回から 8,266 増。47,566 組、サーバーの値だけ）。受領書は、この回に頼んだ gather・research の 1,115 件のうち 316 件が届き、読めた **281 件**を仕分けた（重なりを除いて 235 取引・160 組。新しい稼ぎ手は 0）。base・bsc・ethereum の 799 件は答え待ち。前の回の依頼の答えは 311 取引・207 組で、新しい稼ぎ手は 0。
- 流し見の深掘り候補 3 組（ethereum 0x2166d3a3・0x8fd5df40、base 0x6e098348）は、読めた受領書がどれも両側の売買＝まねない。
- research の単位：**132 本**（取引の無いもの 75）。拾った取引 364 件、うち新しい 68 件。
- DefiLlama：chains_done_this_round 308／376、tvl_share_done 1.0、protocols_with_candidates 171。11 行を判定（protocols/llama-20261223-1527-unseen-addresses-3）。

## 深掘りした相手
| 相手 | 測った数字 | 判定 |
|---|---|---|
| **Avalanche の QiDao** | 12-05 の 3 件でガスの後 +16.3 WAVAX。約 2〜42 分残っていた | **作る候補・小さい**。稼ぎ手が fb_liq_qidao_avax を作り済み（earners/2026-12-23-avalanche-qidao-liquidation） |
| Ethereum の Fluid | 10 時間に 593 件、最大 +14.55 ETH。黒字の窓は見た金庫で 1 ブロック | まねない（earners/2026-12-23-ethereum-fluid-liquidation-crash） |
| Silo v2（Arbitrum・Sonic）・Fraxlend・BAMM | Arbitrum の最大 +34.66 USDC、残り 約 2〜5 秒 | まねない・保留（ledger/batch-20261223-1525-silo2-fraxlend-bamm） |
| Monad の Morpho、TitanX の仲間 | 大口 1 件 +262.92 USDC は 1 ブロック前に割れていない／1 回 約 0.0002 ETH | まねない |

## 次に作る上位
QiDao（作成済み）のほかに、証拠つきで足せる候補は無い。

## 答え待ち
scout-20261223-1515-titanx-family-ethereum・1525-silo2-euler-crash-avalanche・1530-crashaddr-{base,bsc}-*・1535-fluid-ethereum-1205、gather の base・bsc・ethereum。

## 台帳に足す署名（提案）
- 0x3a84f64446e8eada995aa9da2ddbfcd9b5d5d650503b19f024096d04c05ef2a9（Silo v2 の LiquidationCall）
- 0x1c689b2b3b50bd5f6ff6e302f71840c102467517a5761af9541b8a10100f5575（BAMM の MicroLiquidate）
- LogLiquidate（Fluid、0x80fd9cc6…）を ethereum でも数える
