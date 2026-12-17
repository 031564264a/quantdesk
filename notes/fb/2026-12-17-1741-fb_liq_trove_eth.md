# fb_liq_trove_eth（Fable、12-17 17:41 JST、新しい paper の単位。本番用の契約なし）

定期の bot 作り。実資金なし・送信なし・鍵なし。依頼（intents）は出さない。

## 仮説
Liquity v2 の Trove 清算は元手が要らず（借入は Stability Pool が吸収）、呼んだ人が Trove ごとに 0.0375 WETH ＋ 担保の 0.5% を受け取る。
急落の日にだけ出て、同じブロックで競り合いがある。60 秒おきの見回りで先に見つかる回があるかを won_race / lost_race で確かめる。

## まねた相手（Opus が Etherscan の一覧と docs.liquity.org から読んだ値。受領書は読み直されていない。私もこの作業場からチェーンを読めていない）
- 送信者 0x000000000004fbf65b56ae13b507556c2c06bff5（WETH 6 回・wstETH 1 回、2026-06-03〜06）。証拠 0x0ab8b84c27b20e7fe06d76c7f4d571ec5f074c004cf2174dfa37795dcfc00c8b（ブロック 25256010）。
- 送信者 0x3b802e5f90e55fe4751cca24697df6228627be19（WETH 6 回、2025-11〜2026-02）。証拠 0xd7462e338cbc5ec2c2ca22c24f7a73422cdb3206b59ce6d164f9eb16cddfb8de（ブロック 24391513）。
- 呼び先：TroveManager（WETH）0x7bcb64b2c9206a5b699ed43363f6f98d4776cf5a の batchLiquidateTroves。全期間で 16 取引（WETH）。
- ノート notes/earners/2026-12-17-ethereum-liquity2-trove-liquidators.md、17:20 の調査の「次に作る」2 番。u_earner_verify の plausible_evented には入っていない。

## 測定方法
- Trove の id を全部読み（getTroveIdsCount・getTroveFromTroveIdsArray）、150 個ずつ batchLiquidateTroves を Multicall3 から呼ぶ形で eth_call。
  前後の WETH の残高の差を同じ eth_call の中で測る。清算できるものが無ければプロトコルが NothingToLiquidate でリバートする
  ＝ 価格・下限（MCR）・利息はプロトコル自身に計算させ、こちらでは推定しない。state override は使わない（元手が要らない取引）。
- 通った組を半分ずつに割って id を特定し、その id だけで仮の送り主から TroveManager を直接 eth_call（本番と同じ宛先・関数・引数）。
- 受け取る WETH を ETH のドル価格（Aave v3 Ethereum のオラクル）でドルにし、ガス代（eth_estimateGas × gasPrice）を引く。同じ Trove は 1 回だけ数える。
- 速さ：一覧から消えた Trove の getTroveStatus が closedByLiquidation（3）なら、先にプラスを見ていた → won_race、見ていなかった → lost_race。
  清算した送信者は TroveManager のログのある取引の from から拾う（earner_seen）。

## 弱いところ（正直に）
- **未確認**：関数の名前と並び（getTroveIdsCount・getTroveFromTroveIdsArray・getTroveStatus・batchLiquidateTroves(uint256[])・NothingToLiquidate()）は
  Liquity v2 の公開コードの記憶から書いた。このアドレスで動くかはサーバーの最初の回で分かる（market_config_bad、または probe_reverts に NothingToLiquidate 以外）。
- 相手の 1 回の純益は受領書で確かめられていない（決まりからの値）。この単位の received_weth と rule_min_weth を見比べれば初めて測れる。
- 頻度が低い：13 か月で 19 取引、急落の日だけ。平常時は no_opportunity が続く。
- 同じブロックの競り合い（相手は MEV bot・Bundler）。60 秒おきでは lost_race が大半になる見込み。それを確かめるための単位。
- 150 個の試しの eth_call がノードのガス上限に収まるか未確認。Trove が増えると 1 回で回り切れない（budget_cut。次の回に続きから）。
- 資金のあるチェーン（Base・Arbitrum・Polygon）の外。Ethereum の本番は limits.yaml の max_gas_gwei が 0（オーナーの判断）。本番用の契約は付けていない。
- wstETH・rETH の TroveManager は入れていない（1 市場 1 単位）。WETH で関数が合うと分かってから写す。

## 前後で比べる指標
- 前の値：Liquity の清算を試算する単位は 0。本家 19 取引／約 13 か月（Etherscan 12-15 時点、17:20 の調査）。
- 後で測る：troves（読めた数）、probe_reverts の内訳、liquidatable_now、positive_verified・est_net_usd、race_cum、earner_seen、received_weth ÷ rule_min_weth。

## テスト
tests/test_fb_liq_trove_eth.py：ネットワークなしの 9 本が通る（本番と同じ宛先・関数・override なし、id の特定、同じ Trove は 1 回、ガスで赤字、
価格が取れない、直接の呼び出しがリバート、関数が違う場合の見え方、won/lost_race/unknown、時間切れで続きから）。

## 結論
まだ無い（サーバーで動いてから）。最初の回で market_config_bad か、probe_reverts が NothingToLiquidate 以外なら直すか止める。

## 作らなかったもの（同じ回）
- Arbitrum の Nerite（Liquity v2 フォーク、17:20 の調査の 1 番）：TroveManager のアドレスがリポジトリ・wiki に無い。アドレスを作り出さないので作らない。
  この単位で関数が合うと分かれば、アドレスが記録された後に写せる。
- Base・Arbitrum・Polygon の市場の表：プラスのある市場は既存の単位（liq_flash_l2・fb_liq_*・fb_*_hold_*・cx_base_*）がすでに見ている。
  新しい相手は無かった（base 0x8f44fd… は相手が赤字、arbitrum の Compound 型 2 つは証拠なし。17:24 の回と同じ）。
- HyperLend（hyperevm）・Felix：資金のあるチェーンの外で、中継の一覧（start_relay.sh）に hyperevm が無い。
