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

## 4. 00:15 の wiki で来た答え（7 依頼）
- fb-20261220-2350-arb-poly-flash-borrowers3：Arbitrum 0xbe99cf6b・0xe33dcaab は同じ送り主 0x32b527a1（関数 0x11e9f6ec）の **2 プールの輪の裁定**。
  0xceb75846…（block 535,083,948）：プール 0xfb5f69e9 と 0x58c3812d の間で USDC 1,400 ↔ WETH 0.9095、送り主に USDC +0.225、ガス 0.00000897 ETH（約 3 セント）＝約 +0.19 ドル。
  0xb58dc30c…（block 535,083,923）：USDT +0.063、ガス 0.0000151 ETH（約 5 セント）＝ほぼ 0。→ まねない（fb_arb_cycle_* と同じ型、成績 機会 7・プラス 0）。
- fb-20261220-2350-poly-flash-borrower-3ca5fb：0xaf4addbb…（block 99,379,664、0x0000001c → 0xde9c0a7c）は 0x7912e9cb に USDT 0.019、ガス 0.183 POL＝ちり。まねない。
- fb-20261221-0000-bsc-ctoken-liqs：5 市場は古いフォークの残り。0x89bb17af＝dmUSD（name「DEMET」、comptroller 0x3632e782、借入 約 9,390 USDT）、0xeb818d27＝oBUSD（Ola、0x4f92913b、借入 約 255 BUSD）、
  0xd83c88db＝crUSD（Cream、0x589de0f0）、0x5e873f0d＝SETH（0x139152f1）、0x983a727a＝iUSX（dForce、comptroller() は取り消し）。LiquidateBorrow のログは範囲が広すぎて断られた（-32005、**未確認**）。
  7 日 10 件は 1 つの時刻にまとまる（台帳 first=last）＝1 回の掃除。単位は作らない。
- fb-20261221-0005-arb-aave-102442-liqs：0x102442a3 は getCode 1,780 バイト・FLASHLOAN_PREMIUM_TOTAL 9（Aave v2 型）・ADDRESSES_PROVIDER は取り消し。前後 30 分の LiquidationCall 0 件（ブロックの見積もりが外れた可能性、**未確認**）。7 日 4 件が同じ時刻＝1 取引。作らない。
- fb-20261221-0005-op-aave-801e0d-liqs：0x801e0dc6（ADDRESSES_PROVIDER 0x7c8e407d・手数料 5・資産 7 本ほど）の清算 1 件 0x462c4969…（block 160,954,459、担保＝借入＝0x0b2c639c＝USDC、返済 76,271＝0.076 ドル、清算者 0xcfbef4eb）＝ちり。
- fb-20261221-0010-avax-aave-b2e721-liqs：0xb2e7216f（手数料 9＝v2 型、ADDRESSES_PROVIDER 取り消し）、前後 20 分 2 窓とも 0 件（**未確認**）。7 日 2 件。作らない。
- fb-20261221-0010-mantle-aave-5757b1-liqs：0x5757b15f（ADDRESSES_PROVIDER 0xd6243456・手数料 5）の清算 2 件 0x728d6f97…（block 104,443,076）・0x0756188d…（104,667,965）、
  担保 WMNT（0x78c1b0c9）・借入 USDC（0x09bc4e0d）、返済 0.58・0.29 ドル、清算者はどちらも 0x5d521b4f＝ちり。作らない。

## 結論
- この回の単位：0（根拠＝1 取引で閉じて自分に現金が残る、まだ写していない相手が確かめられない）。
- 7 依頼の答えは 00:15 の wiki で全部来た（上の 4）。どれも輪の裁定・ちり・1 回の掃除で、まねる相手 0。台帳 top・flash_borrowers・tx_skim・markets・llama_survey は資金のあるチェーンで「番地が未出」のものが残っていない。
