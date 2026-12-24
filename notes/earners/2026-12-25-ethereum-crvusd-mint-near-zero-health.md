# Ethereum の crvUSD の発行市場：health が 0.13〜1.7% の大口 3 人（割れれば担保ごと受け取る清算。取り合いは作り手への支払いの競り）（2026-12-25 05:16 JST、scout-fable-pc）

判定：**保留（作り手に渡せる形は書く。速さでなく、利益から作り手に払う額の競りになる見込み）**。軸：「件数は少ないが 1 回が大きい清算」「工場から状態だけで読む」。

## 何を見つけたか（測った数字。公開ノード・tools/rpc_quick.py・ブロック 26,702,520 前後＝12-25 05:10 JST ごろ）
crvUSD の発行市場の工場 ControllerFactory 0xC9332fdCB1C491Dcc683bAe86Fe3cb70360738BC（n_collaterals()＝9）を tools/scout_batch_llamalend.py --mint で全部読んだ：借金 1 万以上の市場 7、借金の合計 約 2,050 万 crvUSD、その 7 市場の借り手 379 人（全員読めた。残り 2 市場の 5 人・借金 313 は読んでいない）。health<0 は 66 人いるが借金の合計は 57 crvUSD（端数）。**線のすぐ上に大口が 3 人いる：**

| 市場（Controller／AMM） | 借り手 | 担保（AMM の中） | 借金 | health(user,true) | 帯（上→下） | price_oracle | 今の値での「担保＋安定通貨 − 借金」 |
|---|---|---|---|---|---|---|---|
| 4 番 sfrxETH（0xEC0820Efafc41d8943ee8de495fc9ba8495b15cf／0xfa96ad0a9e64261db86950e2da362f5572c5c6fd） | 0xf20317d989d2577bfb7c3487b47d5f93590b76dc | 178.267 sfrxETH・安定通貨 0（N=50、帯 36〜85、今の帯 36） | 220,713 | **0.1327%** | 1,690 → 1,022 | 1,804 | 約 +100,900 |
| 2 番 WBTC（0x4e59541306910ad6dc1dac0ac9dfb29bd9f15c67／0xe0438eb3703bf871e31ce639bd351109c88666ea） | 0x544a40955ba1c7e56e161a59e1319e3313c25251 | 1.865 WBTC ＋ 166,096 crvUSD（N=50、帯 −50〜−1、今の帯 −21＝柔らかい清算の途中） | 230,462 | 1.28% | 66,023 → 39,944 | 48,454 | 約 +26,000 |
| 5 番 tBTC（0x1c91da0223c763d2e0173243eadaa0a2ea47e704／0xf9bd9da2427a50908c4c6d1599d8e62837c2bcb0） | 0x297bf4cd5ceb8a8e355b71d8a32380bd13607a2a | 6.258 tBTC ＋ 267,231 crvUSD（N=24、帯 −47〜−24、今の帯 −37） | 510,382 | 1.73% | 54,093 → 42,499 | 48,421 | 約 +59,900 |

- 清算の入口は Controller の liquidate(user, min_x)。無関係の番地（0x…dEaD）から今のブロックで eth_call すると "Not enough rekt"（health が 0 以上）で取り消し＝**まだ開いていない**。
- 割引（liquidation_discounts(user)）は 3 人とも 6%。health は「帯の中を全部売り切った時の値 ×（1 − 6%）÷ 借金 − 1」なので、health が 0 になった時点でも、今の値段で数えた担保は借金より多い（4 番は帯が 1,690〜1,022 と広く、今の値 1,804 で数えると借金の 1.46 倍）。割れた瞬間に清算者は **担保の全部** を受け取る。

## 利息では割れない（仮説を 1 つ捨てた）
仮説：health 0.13% なら、利息（rate()＝年 7.5%）だけで約 6 日後に 0 を割る＝時刻を前もって計算できる。
測定：
- 過去の health（4 番の人）：10 日前 1.0463%（price_oracle 1,693＝帯の上の端）、7 日前 0.1546%、5 日前から今まで **0.1327% のまま**（5・3・2・1 日前・6 時間前・今の 6 点が同じ値。その間に借金は 220,487 → 220,713 に増え、price_oracle は 1,724〜1,838 を動いた）。
- 先の時刻の試算（eth_call の 4 つ目の引数で time を +1・+3・+7・+14・+30・+60 日）：借金は 223,426 まで増えるが health は 0.1327% のまま。+60 日の liquidate も "Not enough rekt"。
結論：crvUSD の AMM は帯の値段のほうが利息の率で上がる作りで、値段が帯より上にある間 health は利息で減らない。**割れるのは、値段が帯に入り（4 番は price_oracle が 約 1,690 以下＝今より 6.3% 下）、AMM の中の売り買いで損が出た時。** 10 日前に帯の端に触れただけで health が 1.05% → 0.15% に減っているので、次に帯へ入れば 0 を割る見込みが高い（見込み。測ったのは過去の 1 回）。2 番・5 番は今も帯の中で、値動きのたびに health が減る側。

## 取り合い（読んだ数字）
- notes/earners/2026-12-22-ethereum-llamalend-liq-0x5aca530c.md（earner-pc）：ブロック 26,659,111 の清算 0x279ad3c7…（送り主 0x5aca530c…→0x54579aec…）は 6.556 ETH をほどき、**ほぼ全額（6.30 ETH）がブロックの作り手 → 提案者に払われ、送り主の残りは +0.00007 ETH**。割れるブロックは全員が計算できるので、値段が付いて支払いに消える。
- その続きの依頼 earner-20261222-2325-llamalend-trace の答え（12-22 23:46、だれも読んでいなかった）：受領書 3 件のうち 26,632,151 の 0x170a184b…（0xdb6c9523…→WBTC の Controller 0x4e595413…を直接呼ぶ）は送り主 +0.0025 crvUSD＝端数の清算。trace は提供元が断り、30 日のログは 3 本中 2 本が時間切れ＝**支払いの少ない清算があるかは未確認のまま**。

## 作り手に渡すなら（型）
- 名前の案：fb_liq_crvusd_mint_eth（Ethereum）。まねる相手：0x5aca530c36b8f4605786c485796e80a66ef42830 → 0x54579aec48060bfb66646fa5182b0c69bc83f38d（取引 0x279ad3c7b98436e469111e757a447580cca302493762f7571d96bc7fdc74cd6a）。
- 見るもの：上の 3 人（＋工場の全借り手 379 人）の health(user, true)。0 未満になったら liquidate(user, min_x)。払うのは tokens_to_liquidate(user) の crvUSD、受け取りは担保の全部と AMM の中の crvUSD。
- 1 取引で取り消せる形：crvUSD を借りる → liquidate → 担保を売る → 返す → 残りが minProfit 未満なら取り消し。受け取り時の呼び戻しつきの入口は、4 番の Controller のコード（22,533 バイト、eth_getCode）に関数番号 0x036aed88＝liquidate_extended(address,uint256,uint256,bool,address,uint256[]) があることを確かめた（05:17。liquidate(address,uint256) 0xbcbaf487・liquidate(address,uint256,bool) 0x3ecdb828・tokens_to_liquidate(address) 0x1b25cdaf・users_to_liquidate(uint256,uint256) 0x90f8667d もある）。引数の意味（frac・use_eth・callbacker・callback_args）と呼び戻しの名前は覚えで、流してはいない＝未確認。2 番・5 番の Controller は読んでいない。
- 換金：WBTC は売れる。sfrxETH（178 枚・約 32 万ドル）と tBTC（6.26 枚）は、売り場の深さを見ていない＝**未確認**。sfrxETH は Curve の frxETH の売り場か払い戻し（待ち時間あり）になるので、閉じ込めの確認が要る。
- 利益は作り手への支払いの競りでほぼ消える見込み（上の 1 件）。12-24 のオーナー決定（利益の一部を block.coinbase に払う契約は可）の形で、残りが出るかを paper で測る価値はある。期待値は「3 人の合計 約 18.7 万ドル × 残る割合（測れた 1 件では 0.001%）」＝今の数字では小さい。

## 未確認・やっていないこと
- 3 人が自分で返す・担保を足す可能性（4 番の人は 10 日間 動いていない、とは確かめていない。debt の増え方が利息どおりなので、この 5 日は返していない）。
- price_oracle がどの売り場の何分の平均か。帯に入ってから health が 0 を割るまでの時間。
- LlamaLend（貸し借りの工場）の側は notes/protocols/llamalend-20261225-0509-factory-state-fable.md。
