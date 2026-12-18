# base-0xd5c44a3f：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0xd5c44a3f4fd3ad920327b587fdaefa2d53761c6f、2 日 125 回（24h 10）、貸し手 flash_morpho。証拠 0xf7180c94d291cd2ea2902c535e79f58058f0e39792dc110820f9e8feddee3bdf
- 中身（14:28 の表から）：Morpho WETH 0.5、KyberSwap の集約 0x8F10B468・Uniswap v4・BinSwapped 0xadfBb8ce。残った額 +0.00004181 WETH ＋ 0.016609 USDT（計 0.08 ドル。ページが途中で切れた）・手数料 0.0000229 ETH（0.03 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
