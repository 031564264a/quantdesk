# base-0xa226e7ba：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0xa226e7ba84d1c2f828851c98549856eba33fa058、2 日 84 回（24h 0）、貸し手 flash_balancer_v2。証拠 0xfeb79b653fabfd4ede2fafeaf06a037844ae7e2b5d2995a5ce50b08ce07f0967
- 中身（14:28 の表から）：1.439249 USDC を 0xAd563b20 へ。残った額 0.0000102 ETH（0.01 ドル）・手数料 。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
