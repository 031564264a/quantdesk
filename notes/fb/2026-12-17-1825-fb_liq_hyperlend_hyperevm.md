# fb_liq_hyperlend_hyperevm（Fable、12-17 18:25 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
HyperEVM は本番の損失上限の表に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか
Base・Arbitrum・Polygon で、市場の表（12-17 08:30 UTC の 90 市場）にプラスの証拠がある市場は、どれも既に単位か本番がある
（Aave v3 ＝ liq_flash_l2、Moonwell ＝ fb_liq_moonwell_base・fb_moonwell_hold_base、Morpho ＝ liq_morpho_base・fb_morpho_hold_*、
Aave 型フォーク ＝ fb_liq_aavefork_*・fb_liq_aave2_polygon、Base の小さな cToken ＝ cx_base_*）。残りは Base の 0x8f44fd…（清算 49 件で清算者の純益がマイナス）と
純益 0 の市場だけで、まねる相手がいない。そこで調査ノート（12-17 17:45）の上位 5 のうち、まだ無い 3 位（HyperLend）を作った。

## 仮説
HyperLend（HyperEVM の Aave v3 型、プール 0x00A89d7a5A02160f20150EbEA7a2b5E4879A1A8b）は 24 時間で 283 ドルの清算の利益が出ていて、清算者は 2 人。
同じ形（Morpho のフラッシュ → liquidationCall → 集中流動性のプール直で換金 → 返す）を 60 秒おきに試算すれば、取れる回があるかを数字で出せる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の hyperlend_hyperevm、12-17 の 24 時間。私はこの作業場からチェーンを読めていない）
- 市場の行：清算 2 件・清算者 2 人・プラスの合計 283.12 ドル・遅くても取れた割合 0（どちらも同じブロック）。
- 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b（契約 0x7a0ea1f770eef7e6e4d1233a76db16f797c872b5、関数 0x9038624a）：
  Morpho 0x68e37de8d93d3496ae143f2e900490f6280c57cd のフラッシュ → 担保 0x9fdbda0a…3463・借入 0xb88339cb…630f（返済 1573.65）→
  プール 0x10e8c38b…・0xe7aea6b7…・0xa4abf3ed… に分けて換金。+283.11 ドル。
  証拠 0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3。notes/earners/2026-12-17-hyperevm-hyperlend-0xe2d4f0d5.md。
- 0x372f85418ef5afeb82918a56ed5627c21df3c244（フラッシュ無し、プール 0x1adb0221…）：+0.0033 ドル。証拠 0xbaca83ec…3b11。
- 2 人とも u_earner_verify の plausible_evented には入っていない（根拠は市場の表と稼ぎ手ノート）。

## 測定方法
fb_liq_aavefork_arb_ee40 と同じ流れ（コードは写しで、単位どうしは import しない）。違うところ：
- 取引所のアドレスを私は確かめられないので、書かない。相手が換金に使ったプール 5 つの factory()・token0()・token1()・fee() を起動時に読み、
  同じ工場・同じ手数料の段・同じプールをルート探しに使う（venue_factories・evidence_pools_found に出る）。
- 貸し手は Morpho（src 0）→ プール自身（src 2）。Balancer の Vault は置かない（0）。ステーブルも置かない（基準通貨はオラクルの目盛りが 8 桁のときだけドルと見る）。
- L1 の分のガス代なし。ログの幅 1,000 ブロック（断られたら半分、125 まで）。中継の hyperevm は公開ノード 1 本なので、借り手は 1,500 人まで・ログは 1 回 5 区間まで。
- 契約 live/Contract.sol は fb_liq_aavefork_arb のもの（12-17 14:55 に Opus が中身を確かめた AaveForkLiquidator）と 1 文字も違わない写し。
  live.yaml：guarantor atomic_revert・entry liquidate・chains [hyperevm]・引数はプール・Morpho・0。

## 弱いところ（正直に）
- **速さ**：相手は 2 件とも同じブロック。60 秒おきでは lost_race が大半になる見込み。それを race_cum で確かめるための単位。
- 相手は担保を 3 つのプールに分けて売る。この契約は 1 段につきプール 1 つ。大きい清算では換金の滑りで相手より不利。
- 未確認（サーバーの最初の回で出る）：中継の hyperevm が state override 付きの eth_call を通すか、Multicall3 があるか、
  相手のプールが Uniswap v3 と同じ swap・コールバックの形か、オラクルに WHYPE の価格があるか、Morpho に借入の資産の残高があるか。担保・借入のトークンの名前。
- テストの後半（anvil で埋め込みバイトコードを動かす 4 本）は、この作業場に anvil・solc が無く飛ばされた。同じバイトコードの同じテストは fb_liq_aavefork_arb で通っている。

## 前後で比べる指標
- 前の値：HyperLend を試算する単位は 0（positive_verified 0）。市場の表のプラスの合計 283.12 ドル/24h、遅くても取れた額 0。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、venue_factories、evidence_pools_found、earner_seen。

## テスト
tests/test_fb_liq_hyperlend_hyperevm.py：ネットワークなしの 16 本が通る（決まり・契約の写しと entry・計算・ログ・依頼の中身・won/lost_race・
ログの幅を半分・相手のプールから工場を読む・読めなければルート無し）。anvil の 4 本は道具が無く飛ばし。

## 結論
まだ無い（サーバーで動いてから）。3 日で race_cum が lost_race だけ・sim_positive_step 0 なら止める。market_config_bad・sim_revert_protocol ばかりなら設定か中継の問題なので Opus が見る。
