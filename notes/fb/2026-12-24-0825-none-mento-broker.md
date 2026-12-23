# 作らなかったもの：Mento の両替窓口（Celo）と、くり返しの稼ぎ手の表（2026-12-24、earner-pc）

きっかけ：Money on Chain（fb_arb_moc_rsk）と同じ「定価で作れる・戻せる窓口と DEX の差」が、ほかのチェーンに無いか。ノートに 1 行も無かったのは Mento の Broker・Angle の Transmuter・Gyroscope・Djed・DODO。

## Mento の Broker（0x777a8255ca72412f0d706dc03c9d1987306b4cad、Celo）
公開ノードで直近 8 万ブロック（約 22 時間）の Swap を全部読んだ：29 件（読んだ範囲は 17 本中 8 本。残り 9 本は道具の時間切れ）。受領書を 28 件読んだ。
| 取り手 | 件数 | 1 件の残り | 判定 |
|---|---|---|---|
| 0x4b6ac134（契約 0x60291825） | 15 | 0.04〜76 ドル | **まねない**：地域の商品券のプールから抜く（earners/celo-0x4b6ac134） |
| 0x88c6bd48（契約 0xf73b940e） | 9 | 0.005〜0.023 ドル | 0.05 ドル未満。作らない |
| 0x8ecc6a9a（契約 0x99a32148） | 3 | 0.01〜0.02 ドル | 同じ |
窓口と DEX の差だけで残る額は 1 件 0.02 ドルほど。

## u_earner_follow の表（500 人）から「ほぼ毎回プラス」を選り分けた
条件：4 件以上・85% 以上がプラス・中央値 0.05〜800 ドル → 15 人。値の大きい順と形の違うものから 7 人の受領書を読んだ：Ethereum 0x0000fdf3・0x9019992a・0x8bc4b4f8・0xae326bcd、BSC 0xa8c7f197、Sonic 0xbdabe5d6 は、手持ちのトークンを売るだけ（受け取りが別の通貨）。Avalanche 0xc2d0d7b1 は USDC を 300〜520 枚渡して別のトークンを受け取る形。**1 取引で閉じるものは 0。** 残る 8 人は、7 人が関数から見て公開のルーター経由（0x3593564c など）で、受領書は読んでいない。
学び：この表の「plausible・copyable」は、1 取引で閉じるかを見ていない。

## 送り元の番地のガス代（12-24 08:16、公開ノードの eth_getBalance）
審査済みの単位があるチェーンのうち、**残高 0 は 5 つ**：zksync（liq_aave3_zksync・liq_venus_zksync）、okb（liq_aave3_xlayer）、sei（liq_aave3_sei）、plume-mainnet（liq_morpho_plume）、pls（keeper_liquidloans_pls）。機会が来ても置けない・送れない。linea は 0.000212 ETH で、200 万ガスの送信 0.6 回分（ガス 0.175 gwei）。ほかのチェーンは 2 回以上送れる。
入れるのはオーナー（AI は資金を動かさない）。
