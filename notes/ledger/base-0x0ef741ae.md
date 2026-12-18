# base-0x0ef741ae：Base の Morpho／Balancer フラッシュで 2〜4 本のプールを回す輪

（2026-12-18 15:30 JST、Opus 定期の偵察。入力 wiki status/event_ledger.json flash_borrowers。受領書は 14:28 に作り手が basescan を読んだ値＝RPC では未確認。RPC 依頼 scout-20261218-0630-flash で確かめ直す）

- 台帳（読んだ数字）：借り手 0x0ef741aedaefdb3e7ce9f8f8241ee8f5ba9077c2、2 日 712 回（24h 712）、貸し手 flash_morpho。証拠 0xb551ecbb889570c0432dffb5fb7499cbde26a797206aaaf81d73dab43bee1433
- 中身（14:28 の表から）：Morpho WETH ×2 回、ALTBC 0x59e6f913（WETH→USDT）→ v3 型 0xa41Bc0AF／0xD4489908（USDT→USDC）→ ALTBC 0x8f905f09／0x66C4aa1f（USDC→WETH）。残った額 0.0000218824 WETH を 0xa2162C84 へ（約 0.03 ドル）・手数料 0.0000095 ETH（0.01 ドル）。
- 何をしているか：フラッシュで借りて輪の裁定（清算ではない）。個人の bot・0.2 秒ブロックの速さ勝負・元手不要（フラッシュ）・受け取りは WETH・USDC で換金可。
- 判定：**まねない（今は）**（1 取引 0.1 ドル以下・同型の fb_arb_cycle_base_8a7c が試算プラス 0。notes/earners/2026-12-18-base-flash-borrowers-15.md）
