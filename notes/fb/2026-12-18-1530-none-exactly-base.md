# 12-18 15:30 JST（builder-pc、定期の bot 作り）：Base の Exactly は許可制なので作らない／Fraxlend 型 0xcd055f88・Aave v3 Base は端数

## 仮説
前回（notes/fb/2026-12-18-1430-none.md）の「次に作る条件」：Exactly（Base、exaUSDC 0x61edacb5）の清算者が 2 者以上いて、仮のアドレスからの liquidate の eth_call が許可のエラーで落ちなければ fb_liq_exactly_base を作る。

## 測定（全部サーバーが中継の research レーンで読んだ答え。wiki status/rpc_answers/）
- fb-20261218-1510-exactly-base-receipts・fb-20261218-1510-exactly-receipts-base（15:16 JST）：
  - `exaUSDC.liquidate(借り手 0xbb3f2610…, maxAssets, exaUSDC)`（selector 0x4914c008）を **仮の送り主 0x1111…1111 と 0x…0fbe01 から eth_call → どちらも revert 0xfa5cd00f ＋送り主のアドレス**。手元の keccak で 0xfa5cd00f = `NotAllowed(address)`。
  - 同じ呼び出しを **清算者 0xfdf79d92 から eth_call → revert 0x095bf333 = `InsufficientShortfall()`**（借り手が健全なだけ。Auditor.checkLiquidation も同じ 0x095bf333）。つまり許可の検査は清算者だけ通り、知らない送り主は入口で断られる。
  - 清算者 0xfdf79d92・0xb3361fd7 のコードは同じ ERC-1967 の小さなプロキシ（0x363d3d373d3d363d7f360894…）。受領書 15 件（17 件中 2 件は not_found）：送り主 0x8ae97bb3 → 0xfdf79d92（selector 0x5779b3ef）が 14 件、送り主 0xe66da9a3 → 0x1f631f53（0x47a28206）が 1 件。
  - 取り分は 0x35845b6c に集まる：15 件の合計で USDC 23.885169・cbXRP(0xcb585250) 6.027336・cbBTC 0.00077607・WETH 0.00634239（最後の 1 件は 0xb3361fd7 に WETH 0.000332）。ガス代の合計 0.006659 ETH。例：0x0957fd24…（block 71111774）は USDC +5.149950・ガス 0.000988 ETH。
  - 担保の市場：0x1dcf89df = exacbXRP（資産 0xcb585250）、0x8c2f35c8 = exacbBTC（cbBTC）、0x52ee5238 = exaWETH。Auditor 0x0aeb0bcb の市場は 15 個。
- fb-20261218-1512-exactly-events-base：借り手を集めるイベントは BorrowAtMaturity（topic0 0x66866b47…、topics＝満期・呼び手・受取人）が実際に返る。
- fb-20261218-1500-fraxlend-base：0xcd055f88 は「Peapods Interest Bearing USDC - 114」（資産 USDC、担保 0x42dbe878）。Liquidate（0x821de4e1…）は約 30 万ブロックで 4 件、借り手は全部 0x5301c7dd、返済は 0.075133 USDC・0.007889 USDC など**1 ドル未満の端数**。
- fb-20261218-1500-moonwell-cash-aave-base：
  - Moonwell の **mcbBTC 0xf877acaf の getCash = 1（1 サトシ）・totalBorrows = 57.70 cbBTC、mEURC 0xb682c840 の getCash = 0.017765 EURC・totalBorrows = 291,868 EURC**。どちらも利用率ほぼ 100% で、差し押さえた mToken を引き出せない。fb_liq_moonwell_base の RedeemFailed:14 が 1,152 回なのは試算の誤りではなく市場の状態。
  - Base の Aave v3 0xa238dd80 と Seamless 0x8f44fd75 の LiquidationCall は約 40 万ブロック（約 9 時間強×…計 5 区間）で **1 件だけ**（cbBTC 担保・USDC 借金・返済 2.211962 USDC・清算者 0x139a46da）。

## 結論
- **Exactly（Base）：まねない（許可制）。** liquidate は NotAllowed(address) で許可された口座だけが呼べる。許可を回り込むのは CLAUDE.md 3 に当たるのでやらない。書きかけの単位 fb_liq_exactly_base（未 commit）は捨てた。7 日の取り分は全部合わせて 40 ドル前後で、許可があっても J への寄与は小さい。
- **Fraxlend 型 0xcd055f88（Peapods）：作らない。** 清算は同じ借り手の端数（1 ドル未満）だけ。
- **Aave v3 / Seamless（Base）：新しい単位は足さない。** 清算が 1 件・2.2 ドル。本番 liq_flash_l2 がすでに見ている市場で、機会そのものが無い。
- **Moonwell（Base）：** mcbBTC・mEURC を担保に受け取る清算は、現金が戻るまで 1 取引で閉じない。fb_liq_moonwell_base は担保の市場の getCash が受け取り額より少ないとき intents を出さないのが正しい（改善ループへの申し送り。コードは今回触っていない）。
- 前の値＝fb_ の単位 28 個、後の値＝28 個（増減なし）。
