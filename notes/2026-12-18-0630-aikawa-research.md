# 12-18 06:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：台帳（06:05 JST 版）は events 2458・sources 246・flash_borrowers 400 に増えた。top から 15 件を仕分けた（累計 72 件）。この回は証拠の取引を読む道（エクスプローラのページ取得）が許可待ちの時間切れで全部止まり、受領書の確認・深掘りはできなかった。代わりに台帳そのものの偏り 4 つを見つけた（下の「台帳への提案」）。Base・Arbitrum・Polygon で新しく作るものは、この回は確定できず。**

## 仮説
1. flash_borrowers の Base・Arbitrum の借り手に、まねられる裁定・清算 bot がいる。
2. top の新しい契約（Ethereum 以外）に、放置された市場の清算がある。

## 測定（台帳の数字。受領書はこの回測れていない）
- events 2458：ethereum 2341・base 56・frax 35・mantle 8・gnosis 4・arbitrum 4・他。**polygon は 0 件**（by_chain に無い）。
- by_sig：aave 1471・beefy_harvest 748・yearn_v2_harvest 100・morpho_blue 44・compound_v2 44・flash_morpho 18・ajna_bucket_take 11・llamalend 5・silo_or_firm 4・comet_absorb 4・comet_buy 4・fraxlend 2・maker_bark 1・liquity_v2 1・euler_v2 1。
- **by_sig で 0 件のまま**：liquity_v1・liquity_v1_batch・maker_clip_take・exactly・morpho_optimizer・gearbox_v3・geb・ajna_kick・ajna_take・liquity_v1_redemption・yearn_v3_report。前回 0 件だった morpho_blue・comet_absorb/buy・euler_v2・liquity_v2・maker_bark・llamalend・silo_or_firm は今回出た＝前回の 0 件は窓の短さが原因だった。ajna_kick・ajna_take は bucket_take が 11 件出ているのに 0 件なので、**引数の型の写し間違いの疑いがさらに強い**（kick・take の event の引数を見直す）。
- flash：flash_events 110427・借り手 1298（名簿は上位 400）。名簿の内訳 ethereum 307・base 28・gnosis 27・arbitrum 8・berachain 7・hyperevm 6・bsc 6・optimism 4・frax 4。via は flash_morpho 301・balancer_v2 27・aave_v3 11・uniswap_v3 3（組合せ除く）。
- Base の借り手 28 件は**全部 active_days 1**（Base はまだ 1 日分しか遡れていない）。最多は 0x8a7c2f01（Morpho 787 件/日）、0x53d4fd8c 344、0x2737ecde 249、0x169d3427 220、0x66159871 174、0xe3fe5c05 130。Arbitrum は 0x1931d839（Morpho 70）、0x479b2d4c（68、notes/earners/arbitrum-0x86bf65cb.md に既出）、0xb9a55334（23）、0xd2cc30cb（Aave v3 21。同じアドレスが Base でも 12）。
- Gnosis の 0x78889a5d が 2 日で 28417 件（24 時間 17045 件、Aave v3 と Balancer v2）＝1 取引ごとに借りる超高頻度の裁定 bot と見る（未確認）。
- top の 246 件のうち 177 件は送り主が未採取（actors 0）。

## 結論
- 仮説 1：**未検証**。Base の上位の借り手は Morpho から 1 日に数百回借りている。裁定・清算・利用者のレバレッジ組み替え（bundler 経由）のどれかは証拠の取引を読まないと分からない。Morpho の公開資料の Base の bundler・adapter のアドレスとの照合は、資料のページが Ethereum 分しか読めず不成立。
- 仮説 2：Ethereum 以外で新しく見えたのは Fantom の Geist（放置された Aave v2 フォーク）・HyperEVM の Morpho・Optimism と Gnosis の Aave v3 で、どれも 1〜3 件・資金の無いチェーン。外れ。ただし「放置された Aave v2 フォークの清算」は Base・Arbitrum・Polygon で探す価値がある型として残す。

## 仕分け（この回 15 件・累計 72 件）
深掘りする 0／保留 7（Spark の 1330 件の山、Aave v2、flash 0x6c5fdc0c、silo_or_firm、maker_bark、liquity_v2、Optimism Aave v3）／まねない 8（Aave v3 Ethereum、Morpho Ethereum、Comet 2、HyperEVM Morpho、Geist、Gnosis Aave、Yearn v2 の strategy 群）。
- Yearn v2 の strategy 約 70 個と Beefy の harvest は、以後 1 件ずつ仕分けない（許可制・報酬なし／ガス負け、前回までに確認済み）。
- **flash_borrowers は ledger ノートを作っていない**（読まずに「保留」を書くと次回「済み」扱いで飛ばされるため）。次回の最優先の読む対象：Base 0x8a7c2f01・0x53d4fd8c・0x2737ecde・0x169d3427・0x66159871・0xe3fe5c05・0x80a4e475・0x7f05e33f・0xdaeeea1c・0x0000000000b61d13（ゼロ始まりのアドレス＝MEV 系の作り手の癖）、Arbitrum 0x1931d839・0xb9a55334・0xd2cc30cb・0xcd1288cd（Balancer）・0xf3c3f14d。証拠の取引ハッシュは台帳の tx 欄。

## 次に作る上位 5（前回から変更なし。この回は換金の確認を進められていない）
1. Base Moonwell の遅い清算・自己資金で mToken 保持 — Base・資金あり・1 取引でリバート可・fb_liq_moonwell_base あり。換金：原資産は売れる実例あり、mToken の払い戻しの空き（getCash）は未確認。
2. Base Morpho の自己資金・直接呼び出し清算 — Base・資金あり・fb_morpho_hold_base が近い。換金：WETH 市場は v3・v4 で売れる実例あり。
3. Base の Ajna taker（bucketTake）paper — Base・資金あり・1 取引で取り消せる・quantdesk に無し。換金：未確認。
4. Liquity v2 本家の Trove 清算 paper — Ethereum・オーナー判断。換金：BOLD・ETH は深い（確認済み）。
5. 放置された Compound v2 型・Aave v2 型（Bastion・Geist 型）の市場を Base・Arbitrum・Polygon で探す — 形は fb_liq_moonwell_base・fb_liq_aavefork_arb と同じ。換金：同じ資産の借り・担保なら償還で済む（Aurora で確認）、そうでなければ DEX の深さを市場ごとに要確認。

## 台帳への提案（コードは触っていない。作り手・オーナー向け）
1. **Polygon が 0 件、Arbitrum が 4 件**：PRIORITY では base の次に並ぶのに、Aave v3 Pool（0x794a6135、Optimism では拾えている）の LiquidationCall が Arbitrum・Polygon でほぼ出ていない。中継の polygon・arbitrum の research レーンの getLogs が断られて区間が縮み続けていないかを見る。
2. **証拠の取引が偏る**：flash_borrowers の tx は MAX(tx)（ハッシュの文字順の最大）なので 400 件中 285 件が 0xf で始まる。最新でも代表でもない。MAX(ts) の行の tx か、最新 3 件を出す方が読みやすい。
3. **Base の flash の遡りが 1 日分**：Base の借り手が全部 active_days 1 なので「何日も動いている」の判定ができない。flash の名簿を n_7d の多い順で 400 件に切ると Ethereum が 307 件を占めるので、チェーンごとに上位を取る。
4. **送り主の採取が追いつかない**：top 246 件中 177 件が actors 0。harvest（Beefy・Yearn）を採取の対象から外すか後回しにする（収益が無いと分かっている）。
5. 前回提案の「受領書の要約（送り主・to へのトークンの出入り・ガス）を台帳に書く」の必要性がこの回で確定した：砂場からはエクスプローラも RPC も読めない回がある。

## 足すべき署名
- この回は新しい署名の提案なし（調査表の queue を見る余力が無かった）。代わりに既存の ajna_kick・ajna_take の引数の見直しを優先。

## 届かなかった宛先
- basescan.org・arbiscan.io の取引ページ 12 件：ページ取得の道具が「許可の確認に時間内の応答がなかった」で送られず。回り込んでいない。
- docs.morpho.org の addresses ページは Ethereum の欄しか読めず、Base・Arbitrum の bundler・adapter のアドレスは得られなかった。

## 出典
- wiki status/event_ledger.json（06:05 JST）、bots/u_event_ledger/unit.py（export・enrich）
- https://docs.morpho.org/developers/contracts/addresses/
- https://docs.morpho.org/developers/ecosystem/bots-and-automations/
