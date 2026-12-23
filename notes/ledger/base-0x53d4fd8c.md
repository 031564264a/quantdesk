# base-0x53d4fd8c：フラッシュローンの借り手（flash_morpho）

（2026-12-18 08:30 JST、Opus 定期調査。台帳 status/event_ledger.json 07:58 JST 版。数字は台帳の写し＝サーバー測定。受領書はこの砂場から読めていない）

- 台帳：2776 回（24h 2776）・貸し手 1・12-17 18:26 JST〜12-18 07:50 JST（約 13.4 時間、1 時間あたり約 207 回）。動いた日 1（Base・Arbitrum の記録は 12-17 からなので日数は短く出る）。
- 証拠の取引：0x33192a70e98ca9e45d6f4cc8ce7316e25f9998a1e6de49a098dc6e8ea5ddb41c（中身は未読。blockscout は許可待ちで時間切れ、RPC はプロキシで 403）
- 読み：Base で 2 位の Morpho 借り手。速さから裁定か利用者の組み替えの係か判別できない。fb_arb_cycle_base_8a7c と同じ作りで当てられる。
- 判定：**保留**（受領書未読。u_earner_follow の追跡対象に足せばサーバーが受領書で測れる）

## 12-18 09:30 JST 追記（受領書を読んだ・basescan を web-fetch で）
- 0x33192a70…（送り主 0x74ffc1fd）：Morpho から WETH 0.074076 → プール 0x8f905f09 で USDC 109.225846 → プール 0x66c4aa1f で WETH 0.074078177 → 返す。契約に WETH +0.0000023・USDC +0.0013、手数料 0.0000020 ETH。差し引き約 +0.0017 ドル（ETH 1434 ドル換算）。
- 判定：**深掘り済み・まねない**（ALTBC 型プール 2 つの輪・1 取引 0.2 セント。earners/2026-12-18-base-altbc-flash-cycle.md）。

- 同じ相手の別のノート（scout の自動記録など）：[base-0x53d4fd8c.md](../earners/base-0x53d4fd8c.md)（12-23 整理役が追記）
