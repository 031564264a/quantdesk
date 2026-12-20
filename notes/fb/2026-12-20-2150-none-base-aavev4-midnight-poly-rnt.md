# 作らなかった記録：Base の Aave V4・Morpho Midnight、Polygon の RNT Lend（清算 0 件）

（2026-12-20 21:50 JST、builder-pc。数字はサーバーが中継の research レーンで読んだ RPC の答え。llama_survey で単位の無い貸し借りとして 21:19 の回に依頼したもの）

## Polygon の RNT Lend（プール 0x67dc8037db6309dd5571d82c65f5f593f7da1505、DefiLlama 20.6M ドル）
- 測定（答え fb-20261220-2140-polygon-rntlend-liqs、21:30 JST）：getCode あり（プロキシ）。getReservesList() は **109 資産**、ADDRESSES_PROVIDER 0x717c2a6f…。
  資産の symbol：0xc2132d05 = USDT、aToken 0xfaf2338e = 「aMatUSDT」、借入 0x860debff = 「variableDebtMatUSDT」。
  Aave v3 の LiquidationCall（topic0 0xe413a321…、本家と同じ形）を 7 日（0x5e63f0c〜0x5ec598c ＝ 約 40 万ブロック）→ **0 件**。
- 結論：作らない（7 日清算なし。資産 109 本の多くは実物資産の持ち分と見られる＝**未確認**、売れない担保の閉じ込めの恐れもある）。

## Base の Aave V4（Hub 0xa4d5947e・Spoke 0x17905db0）と Morpho Midnight（0xadedd8ab ほか 3 契約）
- 測定（答え fb-20261220-2135-base-aavev4-midnight-logs、21:31 JST）：6 契約とも getCode あり。40,000 ブロックの窓 4 本（0x4529b04〜0x4584054、約 9 時間分）で 758 本のログ。
  Spoke 0x17905db0 の topic0 は手元の keccak で Supply 0xd986db22（75）・Withdraw 0xfe7813e2（22）・Borrow 0xef181747（11）・Repay 0xd765a026（6）と一致。
  V4 の LiquidationCall(uint256,uint256,address,address,uint256,uint256,uint256,address,bool)＝0x2fe4041f（推測の形、**未確認**）は 0 本。
  ほかの 4 topic のログ（0x4763df43 8 本・data 1 語）は清算にしては data が短い。
  Midnight 0xadedd8ab は 0xbf9d75f8（173）・0x8fd212bc（49）・0xbd88656d（data 22〜27 語、34）など。名前は当てられていない（**未確認**）。
- 結論：作らない。Aave V4 は 9 時間に清算らしいログ無し、入口の ABI が v3 と違い既存の契約が使えず、この PC には solc が無い。Midnight はイベントの正体が分からない。
  見直すなら：Spoke の 4763df43・Midnight の bd88656d の取引（0xaf679ee8…・0x69d54f3d…）の受領書を読んで、清算か利用者の操作かを決める。
