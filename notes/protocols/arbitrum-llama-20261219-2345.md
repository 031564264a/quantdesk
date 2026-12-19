# Arbitrum の DefiLlama 調査：240〜288 行（12-19 23:45 JST、scout-pc）

出どころ：wiki 23:32 版 status/llama_survey/arbitrum.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。head 534,793,092・直近 2,000 ブロック・1,081 行のうち 288 行まで）。ここでは RPC を呼んでいない。前の表（183〜239 行）は arbitrum-llama-20261219-2330.md。

| 行 | プロトコル | TVL(USD) | 判定 | 根拠 |
|---|---|---|---|---|
| 242 | KyberSwap | 16,346 | 取れない（公開の入口の利用者） | 読んだ取引 14 件。送り主 0x307bb20f が swap（0xe21fd0e9）10 回、ほかは 1 回ずつ。候補 0 |
| 243 | Team Finance | 15,861 | 取れない（ロックの利用者） | 読んだ取引 5 件、送り主は 1 回ずつ（multicall・mint・safeTransferFrom）。候補 0 |
| 270 | SoulBound Finance | 9,384 | 取れない（支払いの利用者・係） | 読んだ取引 11 件。0xa9610274 が 0x7908d492 を 5 回、ほかは 0xfd1f4628 を 1 回ずつ。候補 0 |
| 276 | Zoo Finance | 8,642 | 取れない（利用者） | 読んだ取引 4 件、送り主は 1 回ずつ。候補 0 |
| 253・272・277・284 | PRDT・Rain・Azuro・PoolTogether V5 | 13,712・9,165・8,628・6,969 | 触らない（法律） | 予測市場 3・くじ 1（CLAUDE.md 3 章） |

残り 41 行：no_logs 30（Gearbox ほか。アドレスが工場や読み取り用で 2,000 ブロックにイベント無し）・adapter_unreadable 8（Forge SX・Aquarius Loan・Solidly V3・Ithaca Protocol・EXIT10・MM Finance・Sterling Finance・ApeSwap AMM）・no_address 3（TradingStrategy・Ember・Swaap）。

結論：240〜288 行（49 行）に候補のある行は 0、まねる相手はいない。Arbitrum は 288/1,081 行、TVL 6,800 ドルまで見た。ここから下は TVL が 7 千ドル未満で、取り手がいても 1 回の額が小さい見込み（**未確認**）。
