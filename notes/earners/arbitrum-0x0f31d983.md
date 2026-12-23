# arbitrum 0x0f31d983562aab9184e0df378764f063055577d7

2026-12-23 22:52 JST、scout-fable-pc。借り手の名簿（event_ledger の flash_borrowers）で番地がノートに無かった行：24 時間で 116 回、flash_balancer_v2・flash_morpho。

- 送り主 0xd022ba62a6931714982511649d8dd06d75498b83 → 契約 0x0f31d983562aab9184e0df378764f063055577d7（関数 0x7d88f3a4）。
- 証拠の取引：0x7757d47b3c6a082599be1e96502ea20b263ffe8b0d12863a1d491f33f5d28431（ブロック 535,978,225）
- 受領書（tools/rpc_quick.py）：WETH を借り、ARB／WETH の 2 つのプール（0xa6da7d01…・0xbdf67492…、もう 1 つ 0xc6f78049…）を回す輪。契約に残ったのは +0.000268705 WETH、ガス 1,133,718・0.000169705 ETH ＝ 差し引き 約 +0.000099 ETH。
- 読んだのは 1 件だけ。116 回が同じ大きさなら 1 日 約 0.011 ETH だが、未確認。
- 判定：保留（輪の裁定・速さ勝負。元手なし・1 取引で取り消せる・受け取りは WETH。勝てるかは測っていない）。u_earner_verify の判定を次の回に読む。
