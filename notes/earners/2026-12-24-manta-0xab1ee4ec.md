# manta 0xab1ee4eccca4983f910124c91b29c4d4a26e5180
（2026-12-24 01:45 JST、builder-fable-pc。公開 RPC を tools/rpc_quick.py で読んだ。ノード r1.pacific.manta.systems）

- 手口：Compound v2 型の市場 sbSTONE（cToken 0x033f5e084a627cc420980ed9b1476c84a92fc5d4、Comptroller 0x9f53cd350c3ac49ce6ce673abff647e5fe79a3cc）の清算。担保も借入も STONE。
- 稼ぎ手：契約 0xab1ee4eccca4983f910124c91b29c4d4a26e5180（関数 0xebf6e91d、引数は返済額と時刻だけ）、送り主 0x6678235f0b40631364dbba76d6b1d7b788dd20f7。
- 証拠の取引：0xa98f3f6d5bf005787785ba25ff07a8a15da2a5ada9b9a5419681e99bd31e3ff1（ブロック 10381799、ブロックの 2 番目）
- 中身（受領書）：STONE/WETH の集中流動性プール 0x366b51393de6af97b28650148c764113ee9c2fbf（0.01%）の flash で 0.202 STONE → sbSTONE.liquidateBorrow（借り手 0xf5a1970a15b8f59f298465f97bd319b825a81a77、
  借金 0.404149 の半分）→ sbSTONE 525,263,707 を取り上げ（うち 2.8% は市場の取り分）→ redeem 0.212247 STONE → flash に 0.2020202 を返す。
- 残り：+0.010232 STONE（うち 0.000201 は前から持っていた sbSTONE 484,344 の分。この清算の分は 0.010031）。Comptroller のオラクルで 1 STONE = 2,385.88 ドル → 約 24 ドル。
- ガス代：0.005360 ETH（442,111 ガス × 12.12 gwei。ブロックの基本料は 0.00018 gwei）。粗利の約半分。ガス後の残りは粗利の半分ほど（約 11 ドル。ETH の値段は STONE で代用）。
- 速さ：**見えてからの時間は 0 秒**。1 つ前のブロック 10381798 の終わりでは、利息を足しても余裕 +0.00086 ドル（Multicall3 で accrueInterest → getAccountLiquidity を過去のブロックで読んだ：
  10381795 +0.00600、796 +0.00429、797 +0.00257、798 +0.00086。10 秒ごとに 0.0017 ドルずつ減る）。割れる最初のブロックの 2 番目で取っている。
  割れる時刻は 40 秒前から計算できた。順番は優先手数料で買っている（基本料の約 7 万倍）。
- 割れた理由：値段ではなく利息。借入の利息が年 約 1,500%（borrowRatePerBlock 4.756e-7 は 1 秒あたり。時刻だけ進めた eth_call で利息が進み、ブロック番号だけ進めても進まないことを確かめた）、reserveFactor 0.9。
  市場は借入 814 STONE・手元 33.6 STONE・預け 約 130 STONE（残りは市場の取り分）。新しい Borrow は直近 3 万ブロックに 0 件（閉じかけの市場とみられる）。
- 再現：fb_liq_venus_zksync の契約（VenusFlashLiquidator）を state override で仮に置き、ブロック 10381798 の状態・時刻だけ 1 ブロック先で eth_call → +0.010031320 STONE（相手と一致）。
- 優先順 1 の 3 つ：(a) 60 秒以上残っていた → いいえ（0 秒）。(b) 同じ相手が 2 日以上・3 回以上 → いいえ（7 万ブロックに 1 回）。(c) 優先手数料が利益の 1 割より小さい → いいえ（約 5 割）。
- 同じ市場のほかの清算者（塵）：0x928dff78de3464f0ca7bf0e54ddec4afac43fba7（送り主 0x37c47f6b…・0x436f5a0e…。1 取引に 3〜11 人、返済 5e-9〜8e-6 STONE、
  残り 6.1e-8 WETH＝約 0.0001 ドル：0x904c7d63f1afff2905eb87d23723e7e8228a41d78b96108039a4957edbda767d。0x5b449d20…8392 は +3.5e-6 WETH＝約 0.008 ドル）、
  0xeaae8acf4dae48f9cfd8b9c1926afe89ed981419（送り主 0x66eaad87… に +0.0000429 STONE＝約 0.10 ドル、ガス 0.04 ドル：0x62a6d51a…2a4c）。
- quantdesk のカバー：paper の単位 bots/fb_liq_comp2_manta_033f（12-24。live/ なし）。
