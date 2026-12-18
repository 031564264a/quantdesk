# base-0xc5e23ae9：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0xc5e23ae982fe0728224d99e1335d23105666ca85、2 日 74 回（24h 22）、貸し手 flash_morpho。証拠 0xf801834929ec8bceec420d4aff50cfece44c246e1fad9b42965d54040c96fd9b
- 中身（14:28 の表から）：Morpho USDC 217.64、BGCI（0x23418De1）を 0xDA5A63A0 で作る→WETH（0xD38d1AB8）→USDC（ALTBC 0x66C4aa1f）。残った額 +0.027186 USDC・手数料 0.0000027 ETH（0.0038 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
