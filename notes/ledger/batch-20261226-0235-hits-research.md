# 流し見の続きと research の新しい取引（2026-12-26 02:35 JST、scout-pc）

**結論：新しくまねる相手は 0。** 流し見の続き 5,472 件・1,771 組・35 チェーン、research の単位 132 本（結果に取引なし 83 本）・拾った取引 306 件・新しい 4 件、台帳の行 600・借り手 400 を見た。

| チェーン | 送り主 → 呼び出し先 | 回数 | 中身 | 判定 |
|---|---|---|---|---|
| bsc | 0xc5b7d6f7ab10b149699befeeb0fec3ad1e4ac25a → 0xee7ece626064bda1c6afdb8a281afe44eabd3242（0x3c226834・0xfe745a0f） | 3 | 流し見では +28.8 ドル。受領書は公開ノードに無く**未確認**（依頼 scout-pc-20261226-0232-newcomers-bsc）。契約は Permit2・役割つきの権限・ERC6909 の関数を持つ＝運営の係の決済の形とみられる | 保留 |
| hemi | 0xd50f0f5c24da374c089a2a4902badfc300576b94 → 0xb0fa190bc2ef3cd98de3f68989c0eb03cea43aaa | 4 | 0x5d1ea516…：USDC.e 46.69 を払って 21,755 枚を受け取る片道の両替 | まねない |
| linea | 0x9452ed6d → 0x8be024b5・0xc2a1947d、0x55d91845 → 0x53a73e7a（research: ds_scout_bridged_lag_linea） | 3 | 2 件は片道の両替。1 件（0x55506fa6…）は USDC +0.0628 の輪で、ガス 0.0000086 ETH（約 0.014 ドル） | まねない（1 件 約 0.05 ドル） |
| ethereum | 0x43372efa → EntryPoint（research: ds_scout_bundler_profit） | 1 | 0xde37b3c2…：他人の操作の代行。手数料は 0.137 USDC ＋ 0.126 USDT、ガス 0.000144 ETH（約 0.23 ドル。1 ETH ＝ 約 1,568 ドル）。native の受け取りは受領書に出ない | まねない |
| kcs | 0xf0a9bfa8（台帳の未見の行） | 5 | earners/kcs-0xf0a9bfa8 に書いた | 深掘りした |
| cro・ethereum | beefy の harvest 3 行 | 8 | 前の回と同じ行 | まねない |

## 新顔（72 時間以内に現れた送り主）
流し見の新顔 245 のうち、送り主も呼び出し先もノートに番地が無いものは 91。受領書を 1 件ずつ読むと、読めた 34 は全部「出して受け取る」両替で、輪は 0。読めない 57（ethereum 50・bsc 6・fraxtal 1）は依頼に回した（scout-pc-20261226-0232-newcomers-*）＝**未確認**。

## DefiLlama の調査
候補のある行で、送り主がノートに無いのは manta の Bella Protocol だけ（1 件の受け取りが WETH 0.0000001〜0.0000003 ＝ 0.001 ドル未満。Uniswap V3 の位置の契約を通った裁定で、Bella とは別物）。GrizzlyFi（bsc、残高 1.6 万ドル）は受領書を読めないまま＝未確認。
