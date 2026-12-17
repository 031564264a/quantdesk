# fb_liq_aave_mantle（Fable、12-18 01:30 JST、新しい paper の単位＋本番用の契約の写し）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
mantle は本番の損失上限の表の max_gas_gwei に無いので、オーナーが足すまでデプロイも送信も起きない。

## なぜ資金のある 3 チェーンではないか・なぜ 1 つだけか
- 市場の表（wiki status/markets.json、12-18 00:15 JST の版、77 市場）を市場のアドレスで bots/・live/bots/ と突き合わせた。
  Base・Arbitrum・Polygon でプラスの証拠がある市場は、どれも既に fb_ の単位か本番がある。まだ誰も試算していないのは 00:20 の回と同じ顔ぶれ
  （comp2_arbitrum_0xf8ec0f、comp2_base_0x2f90bb・0xb6419c、euler_base、euler_polygon の 2 つ）で、どれも証拠の取引が 0 件。作らない。
- 調査ノート（12-18 00:30）の 1 位の補強（Base の 0xceb3fe7e…、cbBTC 担保・USDC 借入、プール 0xfbb6eed8…）は、新しい単位にしなかった。
  fb_liq_moonwell_base が同じ市場・同じ形（Morpho のフラッシュ＋清算＋プール直の換金）を既に試算していて、重なる。
  そのプールが候補のルートに入っているかは、サーバーの記録でしか確かめられない（この作業場からチェーンを読めない）。
- 「遅くても取れた分」が大きい順に見て、fb_・cx_・ds_ の単位が無い最初の市場が aave_mantle（0.57 ドル/24h、清算者 2 人）。
  機会カード liq_aave_fork:aave_mantle は blocked（型がルーターのアドレスを要るが Mantle は登録が無い）。ルーターを使わない形で作った。
- 12-17 21:30 の回はこの市場を見送っている（相手のプールの取引所が分からず、呼び戻しの名前が違うかもしれない。「サーバーでプールの factory() と呼び戻しを読んでから」）。
  それから 4 時間、読んだ記録は無い。読むのはサーバーでしかできないので、読む役をこの単位に持たせた：起動時に相手のプールの factory() を読んで venue_factories に出し、
  相手と同じ 2 段のルートを本番と同じ取引で試算する。呼び戻しが合えば数字が出て、合わなければ revert_no_data で「合わない」と分かる（下の弱いところ）。
- 見送り：aave_auto_manta_0x2f9bb7（+0.55 ドル・300 秒より後・清算者 1 人。相手 0x2a6b8052… は集中流動性のプール 2 つの flash() で借りていて、
  換金の記録が無い。今ある契約に無い借り方で、証拠も 1 件。カードは ready なので型の側で埋まる見込み）。comp2_avalanche_0xbeb5d4（1 件・同じブロック・自己資金）。

## 仮説
Mantle の Aave v3 型（プール 0x458F2934…1422）は 24 時間で清算 4 件・清算者 2 人。1 人はプール自身のフラッシュ＋集中流動性 2 段の換金で数秒後に取り、
もう 1 人は自己資金で 300 秒より後に取っている（＝遅くても残る分がある）。同じフラッシュの形を 60 秒おきに試算すれば、
清算者が 2 人しかいない市場で、ガス後プラスの試算と、先に見える回があるかを数字で出せる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json の aave_mantle。私はこの作業場からチェーンを読めていない＝受領書は未確認）
- 契約 0xb17ac94078cc90b9a0571b43945e2c279d264054（送信者 0xf22646d6afec57f10c7aafbd4998322e4f5a254d、関数 0x3afce94c）。
  0x9f04e1fc43098f48aba205fac8d5fa12f60fdcf8c942f0a2562b82c9b9832dbb（ブロック 104656018）：プール自身のフラッシュ → liquidationCall
  （担保 WMNT 0x78c1b0c9…4cb8、借入 0x09bc4e0d…0df9 を 70.081971 枚、借り手 0xe51f220d…ae44）→ プール 0x8fb12e95…9a71 で WMNT 392.62 枚 → 0x779ded0c…3736 を 76.265286 枚
  → プール 0x36f66548…13ef で借入の資産 76.175270 枚 → 残り 6.058254 枚。+3.9882 ドル、0s+（数秒後）。
  0xfb82c1ca8106351b53b0c9cb1e383a99dc074418cc9ab9f03b46472346b983f9：同じ 2 段、残り 0.897865 枚、+0.56 ドル。
- まねない（清算の回数だけ数える）：0x9efe22553c33844cf5d40787845acd62d371d324（関数 0x89637572、送信者 0xece26335…02cd）。自己資金・換金なし・300 秒より後、
  +0.4786 ドル（0x09ede339…8108）・+0.0928 ドル（0x132e2611…e10f）。元手が要る形で、取引ごとに取り消せないのでこの単位ではまねない。
- 稼ぎ手のノート：notes/earners/2026-12-17-mantle-aave-0xb17ac940-0x9efe2255.md（12-17 14:05 Opus 調査。同じ 4 件。調査ノート 12-17 14:05 の「次に作る」4 番）。
- u_earner_verify の plausible_evented には入っていない（Mantle で入っているのは別の 4 人）。

## 測定方法
fb_liq_aavefork_avax_b702 を写した（コードは写しで、単位どうしは import しない）。変えたのは 4 点：
1. **貸し手はプール自身（src 2）だけ。** 相手と同じ。Morpho・Balancer は Mantle にあるか確かめられないので置かない（契約の引数は 0）。
2. **換金は相手のプールを直に呼ぶ。** 取引所のアドレスは書かず、Mantle の清算者たちの証拠のプール 10 個の factory()・token0()・token1()・fee() を起動時に読む。
   中継の通貨の先頭を相手が使った 0x779ded0c… にしたので、相手の 2 段（WMNT → 0x779ded0c… → 借入の資産）がそのまま候補に入る（テストで確かめた）。
3. **ガスが見積もれない回は数えない。** Mantle のガスの数はほかのチェーンと桁が違う（L1 に載せる分が見積もりに入る前提）ので、決め打ちの数字を使わず、
   eth_estimateGas が通らなければ price_unreliable（candidates の result は gas_unknown）にして、プラスにも依頼にもしない。
4. MNT は 1 ドルより安いことがあるので、ネイティブの価格の下限を 0.01 ドルにした。
- 契約（live/Contract.sol）は fb_liq_aavefork_arb の AaveForkLiquidator（12-17 14:55 に Opus が確かめた中身）と 1 字も違わない。埋め込みのバイトコードも既にある写しと同じ。
  ガス後プラスのとき、ほかの fb_liq_aavefork_* と同じ形で intents を出す（minProfit は試算の利益の半分）。

## 弱いところ（正直に）
- **オンチェーンは何も確かめていない**（この作業場から中継にも公開ノードにも届かない）。証拠の受領書、プールの型、通貨の名前（USDC・USDT・WETH は推定）は未確認。
- **呼び戻しの名前。** 契約が受けるのは uniswapV3SwapCallback だけ。Mantle の集中流動性の取引所には呼び戻しの名前が違うものがある。
  相手のプールがその型なら、換金つきの試算は全部 revert_no_data になり、この単位は「形が合わない」ことだけを示す。
  名前を足した契約は、機械の関門が許す呼び戻しの一覧に無いと静的検査を通らない（一覧は私が変えない場所にある）。venue_factories に工場のアドレスが出るので、Opus が取引所を見分けられる。
- 相手は数秒後に取っている。60 秒おきでは lost_race になりやすい。残るのは自己資金の相手が拾っている分（1 日 0.6 ドルほど）で、その借入・担保（0xfc421ad3…・WETH）に
  フラッシュと換金のプールがあるかは分からない（証拠のプールに無ければ sim_revert_route）。
- プール自身のフラッシュは手数料がかかる（Aave v3 の既定 0.05%。相手も同じ条件）。
- Mantle の eth_estimateGas が L1 に載せる分を含まないなら、ガス代を少なく見ている（gas_usd が相手の受領書のガス代と比べて小さすぎないかで分かる）。

## 前後で比べる指標
- 前の値：このプールを本番と同じ取引で試算する単位は 0（positive_verified 0）。市場の表：プラスの合計 5.12 ドル/24h、遅くても取れた分 0.57 ドル。機会カードは blocked。
- 後で測る：positive_verified、fail_by_kind の内訳（market_config_bad / sim_revert_protocol / sim_revert_route / sim_negative / price_unreliable / race_lost）、
  race_cum の won_race ÷（won_race＋lost_race）、venue_factories、evidence_pools_found（相手の 2 プールが入るか）、earner_seen、candidates の gas_usd。

## テスト
tests/test_fb_liq_aave_mantle.py：25 本（ネットワークなし 21 本＋ anvil で埋め込みバイトコードを動かす 4 本。anvil の分もこの作業場で動かした。
道具は npm の solc 0.8.24 と anvil）。相手と同じ 2 段のルートが組まれること、プール自身のフラッシュで利益が手数料の分だけ減ること（90 → 89.55）、
ガスが見積もれない回を数えないこと、を確かめる。全体：道具なし 446 passed・68 skipped → 467 passed・72 skipped、道具あり 501 passed・13 skipped → 526 passed・13 skipped。

## 結論
まだ無い（サーバーで動いてから）。3 日で sim_positive_step 0 なら止める。revert_no_data ばかりなら呼び戻しの名前の問題として Opus に渡す。
market_config_bad・price_unreliable が続くなら設定の問題（プールの型・ガスの見積もり）。
