# fb_morpho_hold_robinhood（Fable、12-18 14:35 JST、新しい paper の単位。本番用の契約なし）

## 仮説
fb_ の 28 個で試算プラスが出ているのは「Morpho で自己資金で返済して担保を持つ」型だけ（fb_morpho_hold_base 9・fb_morpho_hold_arb 8、合計 est_net 10.40 ドル。
成績表 14:14 JST）。同じ型を、清算者が少なく 1 件が大きい Robinhood チェーンの Morpho に足せば、プラスの試算が増える。

## まねた相手（数字はサーバーの u_liq_missed＝中継 RPC の測定。wiki status/markets.json 14:15 JST 版の morpho_auto_robinhood_0x9d53d5）
- 市場の行：24 時間で清算 2 件・清算者 2 人・プラス合計 23.22 ドル・最大 23.22 ドル・遅くても取れた割合 0。Morpho Blue（Robinhood）0x9d53d5e3bd5e8d4cbfa6db1ca238aea02e651010。
- 清算者 0x7e7e5a5643123e8f343dc5bf7faba990769a9f67（呼び出し先 0x1977174e0f1fd81e67514019107dde0790028fa4、関数 0xd2126a98、送信者 0x46a5858d2b6b4e442ba52230f5fdd9f0b7b340a1）。
  証拠 0x54d2358f668e1b4247804df878f0dfe3ab50517274a2909feb9b0e281388cddb（block 140642689、+23.22 ドル、返済 8.131223180769837399（18 桁）、
  市場 0x449450db…1d8a、フラッシュ無し・スワップ無し、清算できる状態と同じブロック）。
- 清算者 0x3586aa1db9523bb223916b8ec0405261c8a625e1（notes/earners/robinhood-0x3586aa1d.md：9/26〜10/11 に 106 回・理論の取り分 約 2.37 万ドル・中央値 14.5 ドル。Dune 4216704 の保存結果）。

## 測定方法
fb_morpho_hold_arb の写し（単位どうしは import しない）：Morpho の API で healthFactor ≤ 1.02 の借り手 → オンチェーンで確かめる →
Morpho.liquidate（0xd8eabcb8）を仮の送り主（state override で残高と承認だけ）から eth_call → 担保をオラクル価格で数えた差額 − ガス代。est_net_usd は元手 10 ドルまで。
売って返済額の 9 割に届かない担保は not_sellable。変えた点は 5 つ：
1. 起動のたびに eth_getCode（Morpho）と QuoterV2.WETH9() を確かめ、だめなら market_config_bad で止まる（12-18 の注意「アドレスは eth_getCode / symbol() で確かめる」）。
2. WETH・ステーブルのアドレスを決め打ちしない。WETH は QuoterV2.WETH9() から読み、ETH の価格は「WETH 0.01 個を借入の資産に売った見積もり × API の価格」。
3. 試算の eth_call にガス上限 SIM_GAS（300 万）を付けた（12-18 の注意）。
4. ログの幅は 5,000 ブロック（arb_paper_robinhood と同じ）。
5. 中継の接続切れは 1 回だけやり直す（写し元には無かった）。

## 確かめたこと・確かめられなかったこと
- **RPC では 1 つも確かめていない**（この作業場から公開 RPC は 403。Robinhood のエクスプローラも読んでいない）。Morpho のアドレスと証拠の取引は市場の表（サーバーの RPC 測定）の写し、
  QuoterV2 0x33e885ed0ec9bf04ecfb19341582aadcb4c8a9e7 は bots/arb_paper_robinhood（Uniswap sdk-core の ROBINHOOD）の写し。
- 未確認：Morpho の API が chainId 4663 の借り手を返すか（liq_paper_morpho_hilif の stats では robinhood の api は "ok"）、ガスの通貨が ETH か、
  相手 1 の契約（0xd2126a98）が中で Morpho.liquidate を呼んでいるか（台帳は Liquidate のイベントで拾っている）。
- オフラインのテスト tests/test_fb_morpho_hold_robinhood.py：14 通過・1 飛ばし（anvil が無い）。設定が違うときに止まること・ETH の価格の読み方・ガス上限を足して確かめた。

## 弱いところ（正直に）
- 相手 1 は同じブロックで取っている（遅くても取れた割合 0）。60 秒おきでは lost_race が多いはず。それを数えるのがこの単位の役目で、プラスを約束するものではない。
- 資金の無いチェーン。本番にするには Robinhood での自己資金と live/limits.yaml へのチェーンの追加（オーナーだけ）が要る。持つ型なので機械の関門（ai_live）には出せない。
- 純益はオラクル価格で持てる前提（売値ではない）。

## 前後で比べる指標
- 前の値：Robinhood の Morpho を同じ取引で試算する単位 0（liq_paper_morpho・hilif の Robinhood の shots 0）。fb_ の単位 28 個・positive_verified 18。
- 後で測る：market_config_bad が出ないこと → watching → positive_verified・est_net_usd、race_cum の won_race ÷（won_race＋lost_race）、earner_seen。
- 300 回動いて watching 0 か lost_race だけなら demote でよい。
