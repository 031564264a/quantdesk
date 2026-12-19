# 12-19 18:45 fb_liq_morpho_base_v4：Base の Morpho の清算を Uniswap v4 で売る形（作り手 builder-pc）

- まねた相手：契約 0x0b1fa504a05093060a6214aed75a57aff27ae698（関数 0x9e5faafc。Morpho のフラッシュ → 清算 → 担保を Uniswap v4 の PoolManager 0x498581ff718922c3f8e6a244956af099b2652b2b で売る → 返す）。notes/earners/base-0x0b1fa504.md。
- 証拠の取引：0x60584cf6a79d463984a9a3f87fd4f5155389e1474ae83495e51b78fb1424003a（ブロック 72,059,365）。
- 仮説：fb_morpho_hold_base が「清算できるが v3 では売れない」と数えている分（累計 not_sellable 5,672 回・sell_short 999 回、12-19 18:31 版でいま清算できる 234 件）の一部は v4 なら売れる。相手はそうして、単位が 32 時間前から見ていた借り手 2 人を取った（won_race 4 件のうち 3 件がこの取引）。
- 作ったもの：bots/fb_liq_morpho_base_v4（paper。fb_morpho_hold_base の写しに、売値の見積もりを V4Quoter に替えたもの）。
  - 清算は Morpho.liquidate を仮の送り主から eth_call（借入の資産の残高と承認を state override で置く ＝ フラッシュで借りた直後と同じ）。
  - 売値は V4Quoter 0x0d5e0f971ed27fbff6c2837bf31316121532048d の quoteExactInputSingle（0xaa9d21cb）。道は 直・ETH を挟む・WETH を挟む、プールは hooks 無しの標準の 4 段。全部で売れなければ 1/4・1/16 の大きさでも試す。
  - 純益 ＝ 売って受け取る借入の資産 − 返済 − ガス代。借入の資産が USDC・WETH の市場だけ数える（利益が CASH で残る形だけ）。
  - Quoter は毎時 poolManager()＝PoolManager と ETH→USDC の見積もり（v3 の値段と 5% 以内）で確かめ、合わなければ quoter_unverified として何も数えない。
- 測定（前）：v4 で売る形の単位は 0。fb_morpho_hold_base の累計は プラス 9 件・+3.88 ドル（元手 10 ドルまで・v3 で売れた分だけ）。
- 測定（後）：未測定（サーバーが次の同期で動かす。次の回に成績表の quoter.ok・sim_positive_step・candidates の route を読む）。
- 未確認（RPC は呼んでいない。答え待ち）：相手の受領書の純益と PoolKey（依頼 fb-20261219-1835-morpho-base-v4-seller）、V4Quoter のアドレスと呼び方・売れない担保 0x35e5db67・0xc0634090 の v4 の見積もり（依頼 fb-20261219-1845-v4-quoter-shape）。
- 本番用の契約：無し。v4 は PoolManager.unlock のコールバックの中で swap → settle → take をする契約が要る（この PC に solc が無い）。paper でプラスが出たら、サーバー側（solc あり）で MorphoLiquidator に v4 の売りを足す提案をする。依頼（intents）は出さない。
- 正直な限界：清算と売りは別々の呼び出し（1 取引にまとめた試算ではない）。hooks 付き・標準でない手数料のプールは見ない（相手がそういうプールを使っていれば not_sellable のまま。受領書の PoolKey を見て足す）。
