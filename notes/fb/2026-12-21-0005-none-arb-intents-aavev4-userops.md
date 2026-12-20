# 作らなかった記録：Arbitrum のフラッシュの借り手 2 件（注文の約定と手数料）・Base の Aave V4／Morpho Midnight（利用者の操作）／入力の当て直し

（2026-12-21 00:05 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え（wiki 00:00 JST の版）。自分では RPC を呼んでいない）

## 1. 答え fb-20261220-2340-arb-flash-borrowers-txs（2 取引、どちらも成功）
- 0x9129d0a0…（block 534,615,798、送り主 0xd94a1654 → 0xd6bd77e1、関数 0x828df920、ガス 0.0000159 ETH、ログ 33）：
  0x2cb3b856 が USDC（0xaf88d065）60.05 を出してトークン 0xbd5a1a83 を 0.3905 受け取り、0x37bfae90 に USDC 59.98、0x8c5c5f90 に 0xbd5a1a83 0.00118、0x40bc1e03 に USDC 0.018。
  呼び出し先 0xd6bd77e1・送り主には増えが無い＝**注文の約定（ソルバー／アグリゲーター）で、手数料が第三者に落ちる形**。清算のイベントなし。
- 0xf5c8c42c…（block 534,615,760、0x1ae341a7 → 0x0f1fa534、関数 0xd2526cfd、ガス 0.0000546 ETH）：USDC 500 ↔ WETH 0.3299 ↔ USDT 501.09 の受け渡しで、0x97ccf660 に USDC 0.738・0xa7465ccd に WETH 0.000033（手数料）。送り主・呼び出し先の増えなし＝同じく注文の約定。
- 結論：まねない（1 取引で自分に現金が残る形ではない。手数料は約定役の権限で受け取るもの）。

## 2. 答え fb-20261220-2345-base-aavev4-midnight-txs（2 取引、どちらも成功）
- Aave V4 Spoke の topic0 0x4763df43 の取引 0xaf679ee8…（block 72,885,155）：0x523b2701 が自分を呼ぶ execute（0xe9ae5c53＝ERC-7579 の口座）で、トークン 0xb2000000… 10,000（10 桁）を Hub 0xa4d5947e に預けただけ＝**利用者の預け入れ**。
- Morpho Midnight 0xbd88656d の取引 0x69d54f3d…（block 72,862,880）：送り主 0x01d64c50 → EntryPoint 0x5ff137d4 の handleOps（0x1fad948c＝ERC-4337）。0x982663b7 の 0xcbb7c000 15.48 が 0xadedd8ab へ、Morpho 0xbbbbbbbb から USDC 3,523 が 0x0fb9c0fa へ＝**利用者の借り入れ（user operation）**。
- 結論：両方とも清算でない。Base の Aave V4・Midnight は 21:50 の「作らない」のまま（清算の形が出るまで見直さない）。

## 3. ほかに当て直した入力（00:00 の wiki）
- 市場の表 status/markets.json 56 行：単位も notes も無いのは comp2 の bob・sei・linea・BSC の端数（max_net 0〜0.1 ドル）と Soneium 0.2 ドル。slow_catchable の上位（BSC Valas 2,430 ドル・Gnosis 598 ドル）は既に結論済み（Valas は valBNB の閉じ込め）。
- tx_skim earners 300：資金のあるチェーンで送り主・呼び出し先とも notes に無いもの 0。
- event_ledger flash_borrowers：未出 3 件（Arbitrum 0xbe99cf6b・0xe33dcaab、Polygon 0x3ca5fb89）を依頼。
- event_ledger top：notes・bots に番地の無い市場（BSC の Compound 型 5 本、Arbitrum 0x102442a3・Optimism 0x801e0dc6・Avalanche 0xb2e7216f・Mantle 0x5757b15f の Aave 型）を依頼。
- llama_survey（Base・Arbitrum・Polygon、Derivatives・CDP・Yield・Options・Lending、TVL 2M 以上）で番地が notes に無いもの：どれも 2,000 ブロックの窓でイベント 0（Alchemix v3 Base 2.1M、Yield Yak Arbitrum 3.5M など）。

## 結論
- この回の単位：0（根拠＝1 取引で閉じて自分に現金が残る、まだ写していない相手が確かめられない）。
- 答え待ち（**未確認**）：fb-20261220-2350-arb-poly-flash-borrowers3・fb-20261220-2350-poly-flash-borrower-3ca5fb・fb-20261221-0000-bsc-ctoken-liqs・fb-20261221-0005-arb-aave-102442-liqs・fb-20261221-0005-op-aave-801e0d-liqs・fb-20261221-0010-avax-aave-b2e721-liqs・fb-20261221-0010-mantle-aave-5757b1-liqs。
