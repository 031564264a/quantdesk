# fb_liq_sumer_base（Base の Sumer sdrETH の清算、paper のみ）

（書き始め 2026-12-20 03:45 JST の回・未 commit で残っていたものを、17:21 の回（builder-pc）が RPC の答えで確かめて仕上げた）

- まねた相手：送り主 0xefd516e9653bc000aeee3ba1cce06ad388ff7340 → 契約 0x139a46da68e88a43922d67eacffd71bc381be45a（関数 0x817a50bf）。
  証拠の取引 0xeda2338cbcbd823b41ff318cff9a51cff61178ffbcf3cddfe91540715880f620（Base 72274977・順番 2）。
  市場 0x2aa93d3142d7327307b770dba2e87c97b86b95bc（sdrETH）・comptroller 0x3f2b7c60a7bb8f2dbb779ad14aa0a5614f008d3b。
  受領書（RPC の答え fb-20261220-0025-base-sdr-comp2）：Balancer v3 で WETH 0.371037 を借り → 借金の半分を返し → sdrETH 0.270389 → Redeem 0.377532 ETH → 返す。残り +0.006495 WETH、ガス 0.001208 ETH、ガス後 約 +0.0053 ETH。
  u_earner_verify の判定：base-0xefd516e9.md は unverified（17:21 の wiki）。同じ契約の polygon・mantle・linea のノートは one_sided。

## 仮説
借金も担保も ETH の借り手なら、換金なしで 1 取引（借りる → 清算 → redeem → 返す）が閉じる。相手と同じ liquidateBorrow を仮の呼び手から eth_call すれば、いま清算できる借り手と利益（ETH の残高の差）が分かる。

## 測定（RPC の答え fb-20261220-0345-base-sumer-shape、2026-12-20 04:15 JST、research レーン）
- 市場・comptroller は透明な代理（実装 0xa58ce528…・0xd5bda720…）。sdrETH の underlying() は 0（ネイティブ）、現金 0.690 ETH、借入 7.96 ETH。comptroller の市場は 13。
- getAccountLiquidity（0x5ec88c79）は取り消し、getHypotheticalAccountLiquidity（0x4e79238f）は 2 語（余力・不足）を返す。
- 清算のログ（72,274,000〜72,573,000、約 16 時間）は証拠の 1 件だけ（LiquidateBorrow 0x298637f6…、indexed なし・data 5 語＝単位の読み方と同じ）。
- liquidateBorrow(借り手, sdrETH)（0xaae40a2a、value 0.371037 ETH、仮の送り主に残高を置く）：証拠の 1 つ前のブロック 72274976（0x44ed420）でも latest でも
  取り消し 0x095bf333 ＝ InsufficientShortfall()（手元の keccak で確認）。
  → 呼び方（関数・引数・許可）は通り、comptroller の「不足」の検査で断られた＝許可制ではない。1 つ前のブロックでは借り手はまだ健全で、
  相手は健全でなくなったのと同じブロックで清算している（同じブロックの勝負。60 秒おきの paper では lost_race の見込み）。

## 結論
- paper の単位として出す（形は確かめ済み、許可制でない）。InsufficientShortfall は revert の名前で数える（健全な借り手の試算は機会にしない）。
- 本番用の契約は無い（この PC に solc が無く、確認済みの契約の写しにも value 付きの liquidateBorrow の形が無い）。paper で sim_positive_step と race_cum を見てから決める。
- 清算は 16 時間に 1 件・1 件 約 +0.005 ETH（約 8 ドル）と小さい。成績表で opportunities が 0 のままなら judge の demote でよい。
- 次の回に見る：成績表の fb_liq_sumer_base の borrowers・fail_kind（InsufficientShortfall の数）・sim_positive_step・race_cum。
