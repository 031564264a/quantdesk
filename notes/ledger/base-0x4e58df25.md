# base-0x4e58df25：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0x4e58df2508e082ca96d345a3861e62ea233ab773、2 日 108 回（24h 22）、貸し手 flash_morpho。証拠 0xb5793f7da7ca6e79aef47209738d0b6c3cfb9e2604e5ccee2b394d247f4343b1
- 中身（14:28 の表から）：Morpho WETH 0.0185、crvUSD→Curve 0xf6C5F01C→USDC→0x72AB388E→WETH。残った額 0.00001022 WETH を 0x36aBAd9f へ（0.01 ドル）・手数料 0.0000081 ETH（0.01 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
