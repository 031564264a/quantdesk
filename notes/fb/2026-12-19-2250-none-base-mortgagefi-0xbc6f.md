# 作らない：Base の mortgagefi の候補 0xbc6f6cef（12-19 22:50 JST、作り手 builder-pc）

- 出どころ：notes/protocols/base-llama-candidates-20261219-1300.md の「深掘りする（答え待ち）」＝送り主 0xbc6f6cef…（16 回）→ 契約 0x233cff000bed661bc444f991f764e173e18630da（関数 0x7357f5d2）。
- 測定（RPC の答え scout-20261219-1300-base-llama-senders、answered_at 12-19 14:04:14 JST。eth_getLogs の Transfer・eth_getCode）：
  - 0xbc6f6cef 宛の Transfer は 16 件、全部 USDC（0x833589fc…）で、出どころは 0x498581ff…（Uniswap v4 の PoolManager）。ブロック 72,161,891〜72,163,764、約 125 ブロック（25 秒）おき。
  - 1 回の額は 3,114〜3,373（＝ 0.0031〜0.0034 USDC）。16 回の合計 0.0519 USDC。例：0xed6bec515c2f335feb…（72,161,891、3,244）、0x75223c43b96a3a9df3…（72,162,017、3,373）。
  - 契約 0x233cff00 のコードは 2,686 バイト、関数は 0x7357f5d2・owner()（0x8da5cb5b）・0x91dd7346（v4 の unlockCallback）の 3 つ＝持ち主だけの小さな bot。
- 結論：1 回 0.003 ドルの受け取りで、Base のガス代（1 回 0.001〜0.03 ドル）と同じかそれ以下。**まねない**（受領書のガス代は未確認だが、受け取りの上限が小さすぎる）。
- 同じ答えで、summer.fi の 2 人（0xe97ba425・契約 0x178ff3c7 宛）の Transfer は 0 件、0xdafd208e は invalid_params で読めていない（未確認のまま）。
