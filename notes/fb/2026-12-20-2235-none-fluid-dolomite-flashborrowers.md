# 作らなかった記録：Fluid・Dolomite（清算のログなし）／台帳の Morpho フラッシュの借り手 12（1 回 1〜3 セントの輪の裁定）

（2026-12-20 22:35 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え。自分では RPC を呼んでいない）

## 1. Arbitrum の Fluid（答え fb-20261220-2205-arb-fluid-vault-topics、22:30 の版）
- 仮説：LogLiquidate が 0 件だったのは topic0 の形の違い。
- 測定：vault 1〜5 の全ログ（block 0x1fd82920〜0x1fe76b60、約 3 日、topic0 を絞らず）＝ **19 本だけ**、全部 topic0 0xfef64760（vault 1 が 11・vault 2 が 8、vault 3〜5 は 0）。
  constantsView()（0xb7791bf2）は 5 つとも Liquidity 0x52aa8994・Factory 0x324c5dc1 を返す（本物の vault）。
- 結論：作らない。清算の別の形も無く、3 日で操作 19 回の閑散な vault。前の回の Arbitrum 7 日・Base 2 日の 0 件と合わせて閉じる。

## 2. Arbitrum の Dolomite 本体 0x6bd780e7（答え fb-20261220-2215-arb-dolomite-alllogs）
- 測定：3 窓のうち 1 窓は頭を超えて断られ（−32602）、1 窓 0 本、1 窓（1,500 ブロック）20 本：topic0 0xf4626fd1 8・0x223e16b9 8・0x91b01bae 2・0x2bad8bc9 1・0xbc83c08f 1。
  清算の 0x1b9e65b3 は出ない。
- 結論：作らない（6 分で 20 本の閑散さ。21:40 の 24 時間 0 件と合う）。

## 3. 台帳 event_ledger の flash_borrowers のうち、quantdesk に番地が出てこない借り手（答え 2225・2226）
- Base の Morpho フラッシュ 10（0x3b900fb3 7 日 1,293 回ほか）：標本 10 取引すべて成功、どれも **WETH/USDC/0xfde4c96c などのプール 2〜3 個を回る輪の裁定**。
  手取り（借り手か利益の宛先 0xa2162c84・0x1f553afb など）は WETH +0.0000035〜0.0000243（≒ 0.5〜3.5 セント、1 ETH≒1,430 ドル）、
  USDC +0.0078、ガス 0.0000029〜0.0000434 ETH。ガス後は ±1 セント前後。
  例 0xe8cc6ed935…（block 72,663,686、0x570af9e8）：+0.0000243 WETH・ガス 0.0000126 ETH ＝ 約 +1.7 セント。
- Polygon 0x0a75fb09（0xfc1d3c9dcd…、block 99,230,753）：0x7e13b430 を発行して売る輪、WETH +0.0000095（約 1.4 セント）、ガス 0.151 POL。
- HyperEVM 0xc97c97e4（0xf42b6b6390…）：輪の形でない（2 つの相手がどちらも WHYPE を出し、0xcde75a12 が +2,076 WHYPE）。送り主 +0.036 HYPE。
  持ち高の移し替えか清算か未確認 → notes/earners/hyperevm-0xfffffffffffffdb7.md に書き、u_earner_verify に回す。
- 結論：作らない。Base の輪の裁定は fb_arb_cycle_base_8a7c と同じ型で、成績は sim_revert_swap 246・sim_negative 3・race_lost 1（runner_ds.scoreboard.json）＝
  この型は 1 回 1〜3 セントを奪い合う形で J を増やさない（成績の悪い型は繰り返さない）。

## 4. Polygon 0xe66b1a6c（答え fb-20261220-2220）
- 証拠 2 取引（block 99,086,992・99,087,127）とも送り主が TEL（0xdf7837de）約 7.9 を出し USDC +103.04・+103.83、相手は自分の契約 0xf1d13aa3 だけ（3 者）、ガス 0.0958 POL。
- 結論：12-18 の notes/earners/2026-12-18-polygon-legacy-stable-e66b.md の「まねない」のまま（送り主と自分の契約の入出金で、利益の証拠でない）。

## この回の単位：0（まねる相手が確かめられない）
