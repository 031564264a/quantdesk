# base-0xb701cc6d：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0xb701cc6df8d02b1b8975a0065e171dc8a4994aa4、2 日 116 回（24h 24）、貸し手 flash_morpho。証拠 0x783e1ebeb484c820e1e8aaddca7c850fd0fb0ad242a6f41b8da107cd0f6e28d3
- 中身（14:28 の表から）：Morpho WETH 0.2353、WETH→USDC→NVDAc（TideFi 0x71Def100）→WETH（v3 型 0xCe56168C）。残った額 +0.000007682 WETH（0.01 ドル）・手数料 0.0000053 ETH（0.0075 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
