# base-0x6ea726cb：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0x6ea726cb4d413733cf22b23d5bd00b164b231492、2 日 21 回（24h 0）、貸し手 flash_balancer_v2。証拠 0xe6cd042e826e8077e718cb86d5f96b71aac8c12917e8b9c07c44622faa2820e2
- 中身（14:28 の表から）：0.000176095 ETH を送り主 0xc0fFee8f…（c0ffeefeed.eth）へ（0.25 ドル）。残った額 0.0000485 ETH（0.07 ドル）・手数料 。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
