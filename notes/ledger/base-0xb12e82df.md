# base-0xb12e82df：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0xb12e82df057bf16ecfa89d7d089dc7e5c1dc057b、2 日 47 回（24h 8）、貸し手 flash_aave_v3。証拠 0xb2c1c2ede627bf6c388a2de973bb0755ea6ebe5c10d910ddd0bcd0b0e9ad75b3
- 中身（14:28 の表から）：**Aave の Debt Switch V3（利用者の借り換え）**。稼ぎ手ではない。残った額 —・手数料 —。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
