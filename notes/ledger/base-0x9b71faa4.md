# base-0x9b71faa4：Beefy の strategy（Base）の harvest

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- 送り主 0x03d9964f…（Beefy 自身の keeper、[[sonic-0x03d9964f]]）。24h に 1 回。
- 同じ keeper の受領書は 12-14 に測定済み：受け取り 0.0000102 WETH・ガス 0.0000197 ETH で**呼んだ人は赤字**（notes/2026-12-14-0215-beefy-check.md）。
- 判定：**まねない**（プロトコル自身が赤字で複利のために呼ぶ係）。
