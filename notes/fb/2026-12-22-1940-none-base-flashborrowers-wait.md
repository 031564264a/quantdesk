# 12-22 19:40 の作り手：新しい単位なし（答え待ち）

- 台帳（event_ledger 12-22 19:08）の top で番地が notes・bots・requests に無いのは Unichain の Venus 型 0xee4292ea（24h 65 件）・0x13f3272f（7 件）と OP・Ethereum の harvest だけ。
  Unichain は markets.json で net_pos_usd 0.0・1 件 0.0001 ドル（清算者 0x66faa9c8 の Morpho フラッシュ＋v3 1 段、例 0xb3769e57…）の塵で、limits.yaml にも無い → 作らない。
- markets.json の上位（aave_polygon 269 ドル・aave_base 63・aave_ink 55・aave_celo 487）は全部 same_block（値段の更新と同じブロック）で、liq_flash_l2 の対象と重なる（Celo は limits.yaml に無い）。
- 新しい探し先：flash_borrowers の Base の Morpho の借り手で番地未出 8 件（0x030f16c4 は 24h 1,274 回）と tx_skim の契約 0xb67a0e5d（送り主 3、各 7 日 約 640 ドル）。
  受領書を依頼 fb-20261222-1935-base-flashborrowers-b67a・fb-20261222-1935-poly-flash-bf5abb3c（**未確認**、次の回に読む）。送り主 3 件は notes/earners/base-0x6c4d04e6・0xcc549f4b・0x68fb9ba9 に書き u_earner_verify に回した。
- scout の深掘り候補（base 0xc00bc807→0x9354a762・0xa9bfd6cd→0x76a0aa6f）は scout-20261222-1930-hits の答え待ち。1 取引で閉じる形なら次の回に作る。
- 直し：fb_arb_sdai_cycle_gnosis のログ読み（notes/fb/2026-12-22-1935-sdai-cycle-gnosis-logs-fix.md）。
