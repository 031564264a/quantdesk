# fb_liq_aave2_polygon（Fable、12-17 16:22 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。

## 仮説
Polygon の Aave v2（LendingPool 0x8dFf5E27EA6b7AC08EbFdf9eB090F32ee9a30fcf）は、本番の liq_flash_l2（Aave v3 だけ）が見ていないのに、
24 時間で 17.95 ドルの清算の利益が出ている。清算者は 3 人だけ。同じ形（フラッシュローン → liquidationCall → プール直で換金）を 30 秒おきに試算すれば、
取れる回があるかどうかを数字で出せる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave2_polygon、12-17 の 24 時間。私はこの作業場からチェーンを読めていない）
- 市場の行：清算 4 件・清算者 3 人・プラスの合計 17.95 ドル・最大 15.96 ドル・遅くても取れた割合 0（＝全部同じブロック）。
- 0x5d294e2558f1c610a563a0ec03c2160e5c0de413（契約 0xf1840144…a5c2）：担保 USDC.e・借入 USDT → v3 0xdac8a8e6…255d。+15.9578 ドル。
  証拠 0xe16912ce5f7c5364ebbf62db0b873d9675eff511c1fe471f3949a3e43b8333e9。もう 1 件 0xaf6b295b…bd5a（担保 DAI、+1.9713 ドル、Uniswap v4 経由）。
- 0x71018de060ae368ec4f20e3ebfa208f582f972cd：Morpho（0x1bf0c254…5f67）のフラッシュ → 担保 WPOL・借入 WPOL。+0.0166 ドル。証拠 0x98656a6a…c0da。
- 0x626c36682792ecbbbe25eabd13f8a825bf098292：Balancer のフラッシュ。−0.0203 ドル（小口は赤字）。証拠 0x03ab73e5…da6e。
- 3 人とも u_earner_verify の plausible_evented には入っていない（根拠は市場の表だけ）。

## 測定方法
fb_liq_aavefork_arb と同じ流れ（コードは写しで、単位どうしは import しない）。違うところ：
- Aave v2 の並び：オラクルは ETH 建て・18 桁（USDT の価格からドルに直す）、プールは getAddressesProvider()、v2 に flashLoanSimple は無いので貸し手は Morpho → Balancer だけ。
- 借り手集め：v2 は新しい借入が少ないので Repay（返済した人）のログも読む。さかのぼりは約 230 日。
- 換金：Uniswap v3・QuickSwap v2・Sushi v2 のプール直（最大 3 段、中継の通貨は WPOL・USDC.e・USDT・WETH）。ガス代は L1 の分なし。POL の価格は 0.01 ドルより上なら受け取る。
- 契約 live/Contract.sol は fb_liq_aavefork_arb のもの（12-17 14:55 に Opus が中身を確かめた AaveForkLiquidator）と 1 文字も違わない写し。
  live.yaml：guarantor atomic_revert・entry liquidate・chains [polygon]・引数は v2 のプール・Morpho（Polygon）・Balancer の Vault。

## 弱いところ（正直に）
- **速さ**：相手は 4 件とも同じブロックで取っている。30 秒おきの見回りでは lost_race が大半になる見込み。それを race_cum で確かめるための単位。
- 相手 (1) は Uniswap v4 のプールも使う。この契約は v4 を通れない。
- 未確認（サーバーの最初の回で出る）：Morpho・Balancer に借入の資産の残高があるか、工場のアドレス、中継が Polygon の state override 付き eth_call を通すか。
- テストの後半（anvil で埋め込みバイトコードを動かす）は、この作業場に anvil・solc が無く飛ばされた。同じバイトコードの同じテストは fb_liq_aavefork_arb で通っている。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0（positive_verified 0）。市場の表のプラスの合計 17.95 ドル/24h、遅くても取れた額 0。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、evidence_pools_found、earner_seen。

## テスト
tests/test_fb_liq_aave2_polygon.py：ネットワークなしの 16 本が通る（v2 の並び・ETH 建てのオラクル・安い POL・Repay のログ・依頼の中身・won/lost_race）。anvil の 4 本は道具が無く飛ばし。

## 結論
まだ無い（サーバーで動いてから）。3 日で race_cum が lost_race だけ・sim_positive_step 0 なら止める。
