# ノートに名前の無い仕組みを読んだ結果（2026-12-24 09:10〜09:53 JST、scout-pc）

道具：tools/scout_batch_torex.py・tools/scout_batch_bentobox.py・tools/scout_batch_sigscan.py。読んだのは公開 RPC。

| チェーン | 仕組み・契約 | 測ったこと | 判定 |
|---|---|---|---|
| base・arbitrum | SuperBoring の TOREX（`LiquidityMoved`） | だれでも・元手なし。1 回 約 0.003 ドル（earners/2026-12-24-superboring-torex-liquidity-mover） | まねない（小さい） |
| arbitrum | Abracadabra の WETH 担保 0xc89958b03a55b5de2221acb25b58b89a000215e6 | 12-05 に +7.95・+3.27 WETH（earners/2026-12-24-arbitrum-abracadabra-cheap-mim-liquidation） | **深掘りする**（清算） |
| arbitrum | Abracadabra の GM・ZRO・ENA 担保（箱 0x7c8fef8ea9b1fe46a7689bfb8149341c90431d38）の 11 組 | 箱からの引き出しが「Transfer failed」。不足は大きく見える | 取れない（閉じ込められる） |
| fantom | Abracadabra（箱 0xf5bce507…・0x74a0bca2eeedf8883cb91e37e9ff49430f20a616） | 1 つ目は WFTM の実物が 1.06。2 つ目は組 16、担保は SPIRIT 77,133・WFTM 8,776 など（WFTM は 約 0.0385 ドル）。値段の係が失敗する組が半分 | 取れない・小さい。2 つ目の借り手ごとの状態は未確認 |
| gnosis | Sushi の Kashi 28 組 | 借金の残る 8 組は担保が数十ドルまで | 取れない（小さい） |
| bsc | Sushi の Kashi（箱 0xf5bce5077908a1b7370b9ae04adc565ebd643966）で読めた 46 組（全体は未確認。28 区間中 25 が読めない） | 0x591f6fd601dad61b9565a7896977baf69aa403c2：借金 16,158 USDC に担保 0.58 ETH（約 890 ドル）。最後の利息の計算は 12-09 ＝ だれかが触っている。借り手は読めていない | 保留（借り手の一覧が取れない） |
| ethereum・polygon | Sushi の Kashi・Abracadabra | 組の一覧の依頼は全区間が時間切れか「古い記録は有料」で 0 件 | 未確認 |
| base・arbitrum・avalanche・celo・cro・metis・optimism・polygon・sonic・zksync | GMX V1 型の注文の実行（`ExecuteDecreaseOrder` など 3 つ）と清算の印。OrderBook の実行はだれでも呼べる作り | 数時間〜約 1 日で 0 件（base は約 2.4 時間） | 動いていない。BMX・QuickPerps（base）・Fulcrom も含めて印が出ていない |
| robinhood | Meridian Perps 0xd540f47f214dc7d6d244e62a6ae7e06b586ef44a（表の TVL 240 万ドル） | 依頼 scout-20261223-2230-meridian-robinhood の答え：612 本のログ。ほとんどの取引の終わりに連番の印（0xbf212ba1…）＝運営の係が注文をまとめて流す形とみられる | 取れない見込み（呼び手の番地と許可は未確認） |

流し見の深掘り候補 2 組（ethereum 0x1338c76c74709c88ce875002dec7bed0eaaa1489、optimism 0x1f4c5ae7ade12f51eed2096057d55b7be1c8dbab）は、受領書では片道の売りと自分の売買＝まねない。
