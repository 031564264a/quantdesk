# fb_liq_aavefork_poly_15ec（Fable、12-17 17:24 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。

## 仮説
Polygon の Aave 型フォーク（プール 0x15ec48a46d2d26cf4adf5a39123e4c75e6887fe0）は清算者が 1 人だけで、どの単位も試算していない。
額は小さい（1 件 0.01〜0.04 ドル）が、相手が 1 人なら 60 秒おきでも先に見られる回があるかもしれない。それを won_race / lost_race で確かめる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave_auto_polygon_0x15ec48、12-17 の 24 時間。私はこの作業場からチェーンを読めていない）
- 清算人 0x139a46da68e88a43922d67eacffd71bc381be45a（送信者 0xefd516e9653bc000aeee3ba1cce06ad388ff7340、関数 0x817a50bf）。
- 証拠 0xdd466bfe91b05a3e25c4e0c9f4b9e7204cb0db4cbceca0f75c890158d35b6ad3（ブロック 99152793）：担保 WETH・借入 WPOL 8.135 枚、
  v3 0x0287ef25d7bd3ffec6a3a31f9496c797acd78225 で換金、残り 0.477 WPOL、純益 +0.0109 ドル。フラッシュ無し（自己資金）。
- 12-15 にも 1 件：0x2133b7878205fa114a59bb027a730ac67c814877a5e3c7468ff7a52dc90cc964（scout の推定 +0.039 ドル）。notes/earners/polygon-0x139a46da.md。
- u_earner_verify の plausible_evented には入っていない。

## 測定方法
fb_liq_aave2_polygon の写し（単位どうしは import しない）。違うところ：プール・相手・証拠のプール・相手が清算した借り手、
貸し手は Morpho → Balancer → プール自身（v3 型のときだけ効く）、塵の線 0.2 ドル、60 秒ごと。
契約 live/Contract.sol は fb_liq_aavefork_arb のもの（12-17 14:55 に Opus が確かめた AaveForkLiquidator）と 1 文字も違わない写し。
live.yaml：guarantor atomic_revert・entry liquidate・chains [polygon]・引数はこのプール・Morpho（Polygon）・Balancer の Vault。

## 弱いところ（正直に）
- **このプールが何のプロトコルか・v2 型か v3 型かを確かめられていない。** 機会カード（liq_aave_fork:aave_auto_polygon_0x15ec48）は
  型の確認が execution reverted で 2 回はねられている。単位は v2・v3 の両方の並びを読むが、読めなければ最初の回で market_config_bad が出る。
- 額が小さい：相手の例は返済 0.48 ドルで +0.01 ドル。Polygon のガス（今 280 gwei）で消えやすい。sim_negative が多い見込み。
- 相手は自己資金、こちらはフラッシュローン。Morpho・Balancer に WPOL の残高が無ければ sim_revert_protocol になる。
- Polygon の公開ノードは古いログを断る（fb_liq_aave2_polygon で rpc_denied 31/102 回）。借り手は新しい側のログと相手の例の 1 人から始まる。
- テストの後半（anvil）はこの作業場に anvil・solc が無く飛ばされた。同じバイトコードの同じテストは fb_liq_aavefork_arb で通っている。

## 前後で比べる指標
- 前の値：このプールを試算する単位は 0。市場の表のプラスの合計 0.01 ドル/24h・清算 1 件。
- 後で測る：reserves・base_unit（読めたか）、positive_verified、fail_by_kind の内訳、race_cum、evidence_pools_found、earner_seen。

## テスト
tests/test_fb_liq_aavefork_poly_15ec.py：ネットワークなしの 16 本が通る。anvil の 4 本は道具が無く飛ばし。

## 結論
まだ無い（サーバーで動いてから）。market_config_bad が 3 回続くか、3 日で sim_positive_step 0 なら止める。

## 作らなかったもの（同じ回）
- base の Aave 型フォーク 0x8f44fd754285aa6a2b8b9b97739b79746e0475a7（24 時間で清算 49 件・清算者 1 人）：その 1 人
  0x88900fde4875cc13a0a1f48ff3852cbbb0764669 の例（0x4d3dea6f974eb30040d60f5a04906c7723a9f8a5e458d63a76814ad86c50df6c）は −0.013 ドルで、
  プラスの合計は 0。稼いでいる相手がいないので作らない。
- arbitrum の Compound v2 型 0xf8ec0f87…・0x7d437711…：清算者・証拠の取引が表に無い（プラス 0）。作らない。
- HyperLend・bsc・Ethereum（16:20 の調査の上位 1〜4）：資金のあるチェーンの外。今回は Base・Polygon を先にした。
