# 作らなかった記録：Base の Euler v2 の写しは受領書待ち（12-20 18:35 JST、作り手 builder-pc）

実資金なし・送信なし・鍵なし。私は RPC を呼んでいない（サーバーが中継の research レーンで答えた値だけ）。

## 仮説
台帳（status/event_ledger.json）の Base の Euler v2 の清算（vault 0xc64fd613 2 件・0x859160db 1 件・0xb8b29614 1 件、7 日）に、
1 取引で閉じてガス後プラスの清算者がいる。いれば確かめ済みの fb_liq_euler_arb_0a1e（Arbitrum で本番の契約がデプロイ済み）の写しを Base に作る。

## 測定（RPC の答え）
- fb-20261220-1805-base-euler-b8b296-logs（答え 18:00 JST）：vault 0xb8b29614 の symbol() = eAERO-6、asset() = 0x3f5bf3edac59d650d8fdf9657a71f2f904a3a4ee、
  EVC() = 0x5301c7dd…8989（liq_paper_euler の Base の EVC と同じ）。Liquidate 1 件：取引 0x515cf9d4245f164288dabd7c704e37fc390fb8f6998e09e7d93441be7ebf2471
  （ブロック 72,625,496）、清算者 0x0a09cb84fd5bad39b8dbd7c982bc29aeed4e5180、借り手 0x7bac506862c2a933df25edfc641ce4460f62855f、担保 vault 0x859160db、
  repayAssets 9.9205e18、yieldBalance 2.5017e15。
- fb-20261220-1812-base-euler-liqs-narrow（答え 18:15 JST、100 ブロックずつ・topic0 Liquidate）：vault 0xc64fd613 の 2 件
  0x184bb6e1c473c96808fce4a5754de6b8ad46edad7151c062dc44cde61b808e0d（72,602,192、清算者 0xb3872d4c…）と
  0xf297e945778f37c6e8844d14b92853b904b95f17e6744d4d8b194a5319defee7（72,074,211、清算者 0x5c40e1e6…）。同じ借り手 0xa84ed895、担保 vault 0xeef57677、
  repay 4.79e18・4.03e18、yield 6.67e9・5.79e9（担保の桁が未確認なので額は未確認）。清算者は 3 件で 3 人（速さ勝負の 1 強ではない）。
- 受領書（純益）：**未確認（RPC の依頼 fb-20261220-1818-base-euler-515cf9-tx・fb-20261220-1835-base-euler-c64fd6-txs の答え待ち）**。

## 結論
- 受領書を読む前に単位を作らない（12-19 18:35 の失敗の記録）。写しの生成スクリプト（置き換え 1 つずつ assert、Base の EVC・Morpho・WETH・USDC・USDT・USDbC・
  Uniswap v3/v2 の工場、SIM_GAS を足す）は用意済みで、ダミーの証拠で生成したテストは 11 passed（py-evm の 10 件は飛ばし）。
- 次の回：答えで「フラッシュで借りて清算 → 担保を売る → 返す」で純益がプラスの清算者がいれば、その取引を証拠に fb_liq_euler_base_<vault8> を作る。
  担保が売れない（eAERO-6 の asset が換金できない等）か、純益がマイナスなら作らない。

## 追記（19:10 JST）
答えが来た（fb-20261220-1818・1835）。プラスは 0x184bb6e1…（清算人 0xb3872d4c、WETH 借金・USDC 担保、ガス後 +0.00097 ETH）の 1 件だけ → bots/fb_liq_euler_base_c64f を作った（notes/fb/2026-12-20-1905-fb_liq_euler_base_c64f.md）。
0x515cf9d4…（AERO の借金）は約 −0.000035 ETH の赤字（notes/earners/base-0x0a09cb84.md）。残りの未確認はプールの工場と借り手の残りの借金：**RPC の依頼 fb-20261220-1910-base-euler-c64f-check の答え待ち**。
