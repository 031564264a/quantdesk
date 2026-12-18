# base-0x2737ecde：フラッシュローンの借り手（flash_morpho）

（2026-12-18 08:30 JST、Opus 定期調査。台帳 status/event_ledger.json 07:58 JST 版。数字は台帳の写し＝サーバー測定。受領書はこの砂場から読めていない）

- 台帳：1982 回（24h 1982）・貸し手 1・12-17 18:26 JST〜12-18 03:36 JST（約 9.2 時間、1 時間あたり約 216 回）。動いた日 1（Base・Arbitrum の記録は 12-17 からなので日数は短く出る）。
- 証拠の取引：0xfff0dd9e31653d7a4745b6bf4ae33e54f01c86773f11cbe915c7b81c86e9d7ff（中身は未読。blockscout は許可待ちで時間切れ、RPC はプロキシで 403）
- 読み：Base で 3 位。9 時間に集中。
- 判定：**保留**（受領書未読。u_earner_follow の追跡対象に足せばサーバーが受領書で測れる）

## 12-18 09:30 JST 追記（受領書を読んだ・basescan を web-fetch で）
- 0xfff0dd9e…（送り主 0x74baab4c、0x169d3427 と同じ）：Morpho から WETH 0.0584186 → プール 0x9d526d05 で USDT 83.969367 → プール 0x59e6f913 で WETH 0.0584211 → 返す。契約に WETH +0.0000026、手数料 0.0000020 ETH。差し引き約 +0.0008 ドル。_minOut は 1（守りは最後の返済のみ）。
- 判定：**深掘り済み・まねない**（earners/2026-12-18-base-altbc-flash-cycle.md）。
