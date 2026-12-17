# base-0xca26f7bf：beefy_harvest（harvest）

（2026-12-18 08:30 JST、Opus 定期調査。台帳 status/event_ledger.json 07:58 JST 版。数字は台帳の写し＝サーバー測定。受領書はこの砂場から読めていない）

- 台帳：全 6 件・7 日 6・24h 6・動いた日 1・送り主 0（12-17 23:04 JST〜12-17 23:07 JST）。
- 送り主の見本：見本なし
- 読み：Beefy の Base の strategy。24h に 6 回（台帳の Base 分は 1 日だけ）。送り主の見本なし。Base の Beefy は keeper_paper_beefy が見ていて、harvest の多くは Beefy 自身の 0x03d9964f（219/597）。callReward の表示額と、実際に呼んだときの call fee（simulateV1）が 4000 倍ずれる（[[2026-12-18-base-beefy-callreward-gap]]）。
- 判定：**まねない**（評価額と実際の受け取りがずれる＝換金の確認に落ちる）
