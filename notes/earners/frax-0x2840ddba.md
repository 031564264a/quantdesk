# frax 0x2840ddba8adfde19a137c3918235dca20ad219d1

証拠の取引：0xdd4c9e5d7fdb342188bc78cc0e3cd3afc34fa2b5e4241ec17e24b48c41977ef7

2026-12-24 02:00 JST、earner-pc（tools/rpc_quick.py・公開ノード。清算の一覧は requests/rpc の earner-20261224-0140-dlend-frax-liqs の答え）。

- 送り主 0x287a382d8cb23eb33f9dbcd86182a0252423b08c → 契約 0x2840ddba…（関数 0xcfc4ff9d）。Fraxtal の dTRINITY dLEND（Aave v3 型、Pool 0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2）の清算。
- 71.869926 dUSD を返し、担保 sfrxUSD 61.7316 を Curve 0x5ecfa6940a33a2dad5c473896452f018c6c04577 で売って 75.435249 dUSD。差し引き +3.565323 dUSD が 0xc44dbf42edcc9a2c6e849f2f4721375d6834f2f4 へ。ガス 0.222 FRAX（300 gwei）＝約 0.07 ドル（FRAX 0.332 ドルで計算）。
- **割れた最初のブロックで取っている**：同じ借り手 0x01364de2447805727204d872c9f39857ddfd3d65 の健全度は、1 つ前のブロックで 1.0000000220、30 個前で 1.0000012464。値動きでなく利息で割れた。ブロックの中の 1 番目（取引 6 件）。
- 1 回前の清算（ブロック 39330827、0xf0ab950ce2dbc6af4bff3d9bdcb82e634aafd6e0、0xc9bdc8c4cad4a41672e7a419e52d2ae435884e08db49852e1a6dfa87480f024f）は、割れてから 300〜600 ブロック（10〜20 分）残っていた。担保は売らずに持っている。
- 約 150 日で清算はこの 2 件だけ。
- 判定：まねる（bots/fb_liq_dlend_frax）。時刻に合わせて送る相手がいるので、勝てるかは race_cum で測る。
