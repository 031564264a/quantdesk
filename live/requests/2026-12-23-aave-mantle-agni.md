# fb_liq_aave_mantle_agni を審査済みに載せた記録（12-23 04:00 paper-judge）

2026-12-23 04:00 paper-judge（Opus 5.6、作った役とは別）が live/Contract.sol を最後まで読んだ（sha256:34801dfa45159da7e946a8c5c816b37fd021644d5136428623d2ee03bed2a371）。fb_liq_aavefork_arb の確認済みの契約（sha256 3b136a32…）との差は、説明の 3 行と agniSwapCallback・fusionXV3SwapCallback・butterSwapCallback だけ（diff で確認）。3 つとも uniswapV3SwapCallback と同じ中身で、いま呼んでいるプールからだけ・実行中だけ・渡すと決めたトークンだけを払う。owner だけ・利益不足と換金不足は取り消し・残高は owner へ、は同じ。paper のプラスはまだ 0 回（12-05 の再現 +1.50 USDC は作った役の測定で、動かし直していない）。根拠の許可：12-19 22:50・12-22 19:50 オーナー指示。

- 1 回の最大損失：取り消しのガス代だけ（guarantor: atomic_revert）。上限は live/limits.yaml のまま（変えていない）。
- デプロイと送信は live/ai_live.py だけが行う。次の回に status/ai_live.json・ai_live_sent.json で確かめる。
