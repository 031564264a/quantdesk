# fb_liq_euler_base_c64f（12-20 19:05 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継の research レーンで答えた値だけ）。

## 仮説
Base の Euler v2 の清算（7 日で 3 件）に、1 取引で閉じてガス後プラスで、利益が換金できる通貨で残る清算者がいれば、fb_liq_euler_arb_0a1e の写しで同じ機会を試算できる。

## 測定（RPC の答え）
- fb-20261220-1835-base-euler-c64fd6-txs（答え 18:45 JST）：vault 0xc64fd6138f980a5587412dac75e04363046ae32e は symbol eWETH-38・asset WETH 0x4200…0006・decimals 18、
  担保 vault 0xeef57677 は eUSDC-102・asset USDC 0x833589fc・decimals 6。
  - 0x184bb6e1c473c96808fce4a5754de6b8ad46edad7151c062dc44cde61b808e0d（ブロック 71,602,192）：清算人 0xb3872d4c0cec5b8aaa87b25241364a6025480ee0（送り主 0x7870fc0c233c3d111203979707f271d202cf1b98、関数 0x41e5ea88）。借金 WETH 4.789298 を返し、USDC 6,923.33 を引き出し、
    プール 0x72ab388e・0xd0b53d92 で WETH 4.795 に替える。契約に WETH +0.0026716、ガス 0.0016994 ETH → **+0.00097 ETH**（取引の交換比 1 WETH ≒ 1,445 USDC で約 +1.4 ドル）。
    別の宛先 0xe7eb6410 に WETH +0.0029064（作り手へのチップか手数料。未確認）。
  - 0xf297e945…（ブロック 72,074,211）：清算者 0x5c40e1e6 に WETH +0.0090147、0x6b35dddc に +0.0164744、ガス 0.0165 ETH（送り主 0xacb1aa42）。0x5c40e1e6 だけなら赤字、0x6b35dddc も同じ者なら +0.009 ETH（未確認）。
- fb-20261220-1818-base-euler-515cf9-tx（答え 18:30 JST）：0x515cf9d4…（AERO の借金・WETH の担保）は約 −0.000035 ETH の赤字（notes/earners/base-0x0a09cb84.md）。
- 同じ借り手 0xa84ed895 が 2 回に分けて清算された＝大きな位置。残りがあるかはサーバーの最初の回で分かる（未確認）。

## 結論
- 作った：bots/fb_liq_euler_base_c64f（paper、60 秒ごと）。生成スクリプトで fb_liq_euler_arb_0a1e から写し、置き換えは 1 つずつ数を確かめた。live/ も同じ契約（chains: [base]、Morpho Blue と Base の EVC）。live/ai_reviewed.json には載せない。
- 型の成績：Arbitrum・HyperEVM の Euler の写しは機会 0（清算できる借り手が出ていない）。Base も 7 日 3 件なので機会はまれ。見るのは positive_verified と race_cum。

## 次（未確認・答え待ち）
- fb-20261220-1910-base-euler-c64f-check：相手のプール 0x72ab388e・0xd0b53d92 の工場（Uniswap v3 0x33128a8f か Aerodrome の CL か）、借り手 0xa84ed895 の残りの借金、Base の Morpho Blue の WETH 残高。
- 同じ写しを広げる先：台帳の euler_v2 で BSC の eWBNB-5 0x3ac88afb（7 日 15 件）・eBTCB-4 0x7a455f66（12 件、どちらも 1797243358 付近に集中）→ fb-20261220-1915-bsc-euler-liqs、
  Polygon の 0x1f146505（3 件）・0x6e1eb436・0xabaa6b61 → fb-20261220-1918-polygon-euler-liqs。清算者の受領書でプラスなら、.tmpw/gen_euler_base.py と同じ置き換えでチェーンごとに作る。

## 追記（12-20 19:40 JST、答え fb-20261220-1910-base-euler-c64f-check、19:16 JST）
- 相手のプール 0x72ab388e の factory() = 0x0bfbcf9f…（Uniswap v3 の工場 0x33128a8f ではない。WETH/USDC fee 100）。この契約の道には入らない。もう 1 つの 0xd0b53d92 は工場 0x33128a8f の WETH/USDC fee 500（道に入る）。
- 借り手 0xa84ed895 の eWETH-38 の debtOf = 0、eUSDC-102 の balanceOf = 0＝証拠の位置は閉じている（残りなし）。accountLiquidity は 0x43855d0f で取り消し（借金が無い印と見られる。名前は未確認）。
- Base の Morpho Blue の WETH 残高 0x1392cd69621eb078b738（約 92,400 WETH）＝借りる額は足りる。
- 成績表（19:15 の版）：runs 10、errors 0、no_opportunity 10、accounts 9、active_vaults に 0xb8b29614（1）・0xc64fd613（0）、sec 15.32。
