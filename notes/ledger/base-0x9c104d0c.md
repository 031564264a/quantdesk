# base-0x9c104d0c：フラッシュローンの借り手（flash_morpho,flash_uniswap_v3）

（2026-12-18 08:30 JST、Opus 定期調査。台帳 status/event_ledger.json 07:58 JST 版。数字は台帳の写し＝サーバー測定。受領書はこの砂場から読めていない）

- 台帳：83 回（24h 83）・貸し手 2・12-17 18:26 JST〜12-18 01:51 JST（約 7.4 時間、1 時間あたり約 11 回）。動いた日 1（Base・Arbitrum の記録は 12-17 からなので日数は短く出る）。
- 証拠の取引：0xfd30910b5145f98d50c205ad86977f48112690b97efc0b24c43b4dbc31513d8b（中身は未読。blockscout は許可待ちで時間切れ、RPC はプロキシで 403）
- 読み：Morpho と Uniswap v3 のフラッシュ（flash swap）を両方使う珍しい借り手。v3 の flash を使うのは輪の裁定に多い形（一般論）。
- 判定：**保留**（受領書未読。u_earner_follow の追跡対象に足せばサーバーが受領書で測れる）

## 12-18 09:30 JST 追記（受領書を読んだ・basescan を web-fetch で）
- 0xfd30910b…（送り主 0x888888884b3a…、関数名は fulfillBasicOrder_efficient_6GL6yc と表示＝名前を偽装した selector とみる・推測）：Morpho から WETH 0.0244428 → v3 型プール 0xc211e1f8 で cbBTC 0.00077047 → v3 型プール 0x720651de で tBTC 0.000772294 → Uniswap v4（手数料 3499）で ETH 0.0244488 → WETH に包んで返す。契約に WETH +0.0000060（約 0.0087 ドル）、手数料 0.0000038 ETH（約 0.0055 ドル）。差し引き約 +0.003 ドル。
- 読み：cbBTC/tBTC/ETH の 3 本の輪。種類は「フラッシュの輪（裁定）」。quantdesk の fb_arb_cycle_base_8a7c と同じ種類。
- 判定：**深掘り済み・まねない**（1 取引 0.3 セント・速さ勝負）。
