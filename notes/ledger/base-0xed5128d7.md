# base-0xed5128d7：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0xed5128d718fb056e77728c78d738cee01bcf1841、2 日 163 回（24h 28）、貸し手 flash_morpho。証拠 0xf5f78cc7c4c748a15aff1d8aaba10311736ffacae6cc507ed5303fc770623cf6
- 中身（14:28 の表から）：Morpho USDC 37.02、0x7A330003 で TSLAc（株のトークン 0xb2000000…0cD0）を買い Uniswap v4 で売る。残った額 +0.006023 USDC・手数料 0.0000028 ETH（0.004 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
