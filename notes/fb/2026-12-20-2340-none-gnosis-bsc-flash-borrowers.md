# 作らなかった記録：Gnosis・BSC のフラッシュの借り手（全部 1 回 0.1〜3 セントの輪）／入力を一通り当て直して未着手 0

（2026-12-20 23:40 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え（wiki 14:30 UTC の版）。自分では RPC を呼んでいない）

## 1. 答え fb-20261220-2305-gnosis-flash-borrowers-txs（3 取引、全部成功）
- 0xa5445212…（block 49,877,450、送り主 0x3033c4d3 → 0xfb9b3e54、0xfc3d1e8c、ログ 36）：送り主に GNO（0x9c58bacc）+0.00000028 だけ。ガス 0.0000097 xDAI。
- 0xeb339d38…（block 49,882,842、0xe92f4528 が自分を呼ぶ 0x32000000、ログ 39）：WXDAI +0.002483、ガス 0.001374 xDAI ＝ 約 +0.1 セント。
- 0xdf1f64b8…（block 49,841,129、0x1ba90f0d → 0x623d5d62、0x9f01d23d、ログ 59）：契約に sDAI（0xaf204776）+0.02207、ガス 0.00128 xDAI ＝ 約 +2.5 セント。
- 台帳の大口 0xa1a9cc16・0x75a58ba0（7 日 4.3 万回）は scout が「まねない（WXDAI +0.0025）」済み（notes/ledger/batch-20261220-2310-answers2240.md）。

## 2. 答え fb-20261220-2305-bsc-flash-borrowers-txs（8 取引、5 件 not_found）
- 0xe5031ff0…（block 139,962,237、→ 0x6bf66b8f）：契約に USDT +0.00148・WBNB +0.000053、ガス 0.0000278 BNB ＝ ほぼ 0。
- 0x9f5bcaec…（block 139,961,541、→ 0xc3d6375f）：WBNB +0.000093、ガス 0.000052 BNB ＝ 約 +2.5 セント。
- 0x7aecd1d8…（block 139,951,490、→ 0x6ec4cc88）：送り主・呼び出し先に増えなし（USDT 295 と WBNB 0.663 の交換、0x968dd9eb に WBNB 0.0005）。
- 清算のイベントは 0 件。

## 3. ほかに当て直した入力（どれも未着手 0）
- u_earner_verify の plausible 2,426 本のうち清算 18 本：全部既出（Gnosis 0x1e3a7ad5 は RealT の閉じ込めで「まねない」済み）。
- 台帳 top（資金のあるチェーン・n_7d≥10）：Base 0xdc7810b4＝mWELL（Moonwell の持ち場）、Base・OP の Exactly は許可制、Base の Ajna は LP の報酬、Beefy の収穫は keeper_paper_beefy が見ている。
- 台帳 llamalend・liquity_v2・fraxlend・comet・silo（L2）は 7 日 1〜5 件で既出か端数。

## 結論
- この回の単位：0（根拠＝1 取引で閉じてプラスの、まだ写していない相手が確かめられない）。輪の裁定は fb_arb_cycle_base_8a7c・_arb_479b の成績（機会 7・プラス 0）から繰り返さない。
- 答え待ち：fb-20261220-2340-arb-flash-borrowers-txs（Arbitrum の Morpho のフラッシュの借り手 0xd6bd77e1・0x0f1fa534、未確認）。
