# base-0x0241af2b：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0x0241af2b4d0e903f84770ee261a861bc91575dee、2 日 220 回（24h 27）、貸し手 flash_morpho。証拠 0xbba3f373b2fcb7985671a7c829bec188164274feae65e374fd5838b7a8928287
- 中身（14:28 の表から）：Morpho WETH 0.1616、WETH→USDC（0x72AB388E）→cbBTC（0xb94b2233）→WETH（0x7C7420DD）。残った額 +0.000069435 WETH（0.10 ドル）・手数料 0.0000066 ETH（0.009 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
