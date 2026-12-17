# fb_morpho_hold_arb（Fable、12-17 15:00 JST、新しい paper の単位。本番用の契約なし）

オーナー指示（12-17 14:04）：「fable に、稼いでる bot をまねするかたちで作らせてください。」調査（notes/2026-12-17-1405-aikawa-research.md）の順位表 7 番。

## 仮説
Arbitrum の Morpho Blue（0x6c247b1F6182318877311737BaC0844bAa518F5e）は清算者が 2 人だけで、プラスの 1 件は 300 秒より後に取られている。
相手と同じ「自己資金で返済して担保を持つ」形を 60 秒おきに試算すれば、先に見つけられる。

## まねた相手（数字はサーバーの u_liq_missed、12-17 14:00 JST の 24 時間。notes/earners/2026-12-17-arbitrum-0xb1c7571c.md）
- 市場の行 morpho_arbitrum：清算 9 件・清算者 2 人・遅くても取れた割合 0.71・遅くても取れた額 1.60 ドル。
- 0xb1c7571cd7c3ae3a812b27186a7eb5bc8dfe665d（呼び出し先 0x538d7d33…352e、関数 0xc6fe8747）：フラッシュ無し・スワップ無し。
  証拠 0x51e25c28ad77e2a93bc6e410835fa3b248fc8ec1715a53b1ad349a654de840a8（+1.60 ドル、>300 秒）。
- 0xb41b4f02e1d0d9680a820568d00740121c86b4fb：Morpho を直接（関数 0xd8eabcb8、単位が試算するのと同じ関数）。6 件とも 0 ドル級
  （例 0xa0e444c2a150406c29839390236f015757f2ae51e82902efd4c75a6b44ab1c30、−0.0052 ドル）＝ 塵まで取ると赤字、という見本。単位は見込み 0.02 ドル未満を試算しない。

## 測定方法
fb_morpho_hold_base と同じ（コードは写しで、単位どうしは import しない）：API で借り手 → オンチェーンで確かめる →
Morpho.liquidate を仮の送り主（state override で残高と承認だけ）から eth_call → 担保をオラクル価格で数えた差額 − ガス代（L1 の分 0.01 ドル）。
est_net_usd は元手 10 ドルまで。ETH の価格は Uniswap v3 の WETH/USDC 0.05% の slot0（ガス代の換算だけ）。

## 弱いところ（正直に）
- 未確認：Morpho の API が Arbitrum（chainId 42161）の借り手を返すか（返さなければ watching 0 のまま。そのときはログから借り手を集める形に直す）。
- 純益は担保をオラクル価格で持てる前提（売値ではない）。1 取引で完結しないので機械の関門には出せない。本番はオーナーの判断（自己資金）。
- 額が小さい（24 時間で 1.60 ドル）。Arbitrum の Morpho の担保は売り場が薄いもの（PT など）が多く、持った後の出口は別に調べる必要がある。

## 前後で比べる指標
- 前の値：同じ取引を試算する単位は 0。市場の表の遅くても取れた額 1.60 ドル/24h。
- 後で測る：watching（API が返すか）、positive_verified と est_net_usd、race_cum の won_race ÷（won_race＋lost_race）、earner_seen。
