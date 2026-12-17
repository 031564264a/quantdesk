# fb_moonwell_hold_base（Fable、12-17 17:24 JST、新しい paper の単位。本番用の契約なし）

定期の bot 作り。実資金なし・送信なし・鍵なし。依頼（intents）は出さない。

## 仮説
Base の Moonwell には、清算できる状態のまま 5 分以上残る借り手がいる。fb_liq_moonwell_base は「フラッシュで借りて担保を売って返す」形なので、
売るプールが無い・売ると足りない担保（EURC など）を見送っている（fail_by_kind：sim_revert_protocol 755・dust_skipped 1415・プラス 1 回）。
相手は売らずに押収した mToken を持つ。同じ取引（mToken.liquidateBorrow を自己資金で直接）を試算すれば、残っている額を数えられる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json、12-17 の 24 時間。私はこの作業場からチェーンを読めていない）
- EOA 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（送信者＝清算者、関数 0xf5e3c462 ＝ liquidateBorrow(address,uint256,address)、フラッシュ無し・スワップ無し）。
- 0x7128f32781df348beded136abfd2644c7b8f13f5854274fae4125ab0042ff0fc：mWETH に返済 0.2029 WETH、押収 mEURC。+28.69 ドル、300 秒より後。
- 0xb25917e016b2cf41c69463e721f7fc1f9ba02bc1855293c48ff8c8bc6f10a6ed・0x991d6928f2637a0c41df40aa2216e9aaacf4aa5c7bfa647ef716c316299a5ee4：mUSDC に返済 2.70・2.58 USDC、押収 mWETH。各 +0.25 ドル、300 秒より後。
- 市場の行 comp2_base_0x628ff6：清算 3 件・清算者 3 人・遅くても取れた割合 1.0・遅くても取れた額 28.83 ドル。
- ノート notes/earners/2026-12-17-sei-0xb8bca973.md（sei でも同じ動き）。u_earner_verify の plausible_evented には入っていない。

## 測定方法
- 市場・借り手・shortfall の読み方は fb_liq_moonwell_base と同じ（コードは写し。単位どうしは import しない）。60 秒ごと。
- 試算：借入の mToken の liquidateBorrow(借り手, 返済額, 担保の mToken) を仮の送り主から eth_call。仮の送り主には state override で
  借入の資産の残高と承認だけを置く（fb_morpho_hold_base と同じやり方）。戻り値 0 のときだけ数える。
- 受け取り：Comptroller.liquidateCalculateSeizeTokens の量 − protocolSeizeShareMantissa。exchangeRate とオラクル価格でドルにし、返済とガス代を引く。
- est_net_usd に入れるのは元手 10 ドルまでで、担保の市場の現金（getCash）が足りる分だけ。上限なしの額は full_hold_usd_now（観測）。

## 弱いところ（正直に）
- 純益は「mToken をオラクル価格で持てる」前提（売値ではない）。売れない担保ほどここに残る。持った後の値下がりは見ていない。
- liquidateBorrow の戻り値は成否だけ。受け取る量は同じブロックの読み取りからの計算で、取引の戻り値そのものではない。
- protocolSeizeShareMantissa が読めなければ 3% と仮に置く（seize_share_src: default と出る）。倍率 1.10 なら取り分は返済の約 6.7%。
  相手の例は約 10%（サーバーの数字）なので、どちらが正しいかはサーバーの最初の回で見比べる。
- 本番には自己資金と、持った mToken の扱いの決めが要る（オーナーの判断）。atomic_revert ではないので機械の関門には出さない。
- anvil・solc がこの作業場に無く、EVM 上のテストは書いていない（ネットワークなしのテストだけ）。

## 前後で比べる指標
- 前の値：Moonwell で自己資金・保持の形を試算する単位は 0。fb_liq_moonwell_base は 1,387 回で positive_verified 1・est_net_usd 0.0468 ドル、race_cum は lost 24・unknown 144。
- 後で測る：positive_verified・est_net_usd（元手 10 ドルまで）、full_hold_usd_now ÷ full_capital_usd_now、race_cum、earner_seen、seize_share_src。

## テスト
tests/test_fb_moonwell_hold_base.py：ネットワークなしの 14 本が通る（相手と同じ宛先・関数・override は残高と承認だけ、元手の上限、取り分の計算、
戻り値が 0 でない・リバート、引き出せない担保、塵、市場の不一致、won/lost_race）。

## 結論
まだ無い（サーバーで動いてから）。3 日で sim_positive_step 0 か、model_only・sim_revert_protocol ばかりなら止める。
