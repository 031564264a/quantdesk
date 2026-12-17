# 12-17 16:20 あいかわさんと同じ方法での稼ぎ手調査（定期実行、オーナー指示 15:40「常時行なって」）

方法：notes/sources/aikawa-hibiki.md・notes/2026-12-16-1915-aikawa-same.md・notes/2026-12-17-1405-aikawa-research.md の通り。手口を考え出さない。清算のイベントから稼いだ主体を見つけ、受領書の「受け取り − 支払い − ガス」で確かめた数字を使う。**14:05 の調査で取り上げなかった清算者だけ**を新しく見た（notes/ の全文にアドレスの先頭 10 文字が出ていないもの）。

## 仮説
1. 14:05 の調査は「>300 秒の遅い清算」を優先したので、同じ表の「同じブロックで取られた中〜大口（+5〜300 ドル）」のうち、まだノートの無い清算者が残っている。
2. その中に quantdesk の型（liq_flash_l2 の Aave v3 フォーク）にそのまま当てはまる市場がある。
3. 多チェーンで動く 1 つの送信者が、清算とバックランの両方をしている（既存ノートのバックランの送信者が清算にも出ている）。

## 測定（どこから取ったか）
- **サーバー測定**：wiki status/markets.json（u_liq_missed、12-17 16:15 JST の 24 時間）。89 市場・19 チェーン・1,318 件。証拠の時間区分：same_block 51、>300 秒 37、0 秒＋ 4、60 秒＋ 2 など。**>300 秒でプラス（0.05 ドル以上）は 20 件・計 47.77 ドル**（14:05 は 19 件）。
- 新しい清算者（ノートに無い）は 30 件ほど。額のあるものを 6 本のノートにした。
- **私（Opus）は受領書を読み直していない。** 砂場から bsc-dataseed.binance.org・rpc.hyperliquid.xyz はプロキシで接続拒否（14:05 と同じ）。Dune の公開クエリ（HyperLend 8023533・8023739、Venus 6684784・6743866）は保存結果が期限切れ。アカウントは読み取り専用で再実行できない。
- u_earner_verify の plausible_evented は 9 件（14:05 から増えていない）。

## 新しいノート
| # | チェーン | 市場 | 稼ぎ手 | 証拠 | 1 回の純益 | 速さ | 換金 | 元手 | quantdesk | ノート |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | hyperevm | HyperLend Pool 0x00a89d7a… | 0xe2d4f0d5…（契約 0x7a0ea1f7…） | 0xf1ee11de… | +283.11 | 同じブロック | hyperevm Morpho フラッシュ → v3 4 段 | ガスだけ | **無い** | earners/2026-12-17-hyperevm-hyperlend-0xe2d4f0d5.md |
| 2 | ethereum | Aave v2 0x7d2768de… | 0x4a29b283… | 0x9f20ab43…（2 件） | +175.9 | 同じブロック | Morpho フラッシュ → v3・v4・curve 6 段 | ガスだけ | **無い**（targets は v3 と Spark だけ） | earners/2026-12-17-ethereum-aave2-0x4a29b283.md |
| 3 | bsc | Aave v3 0x6807dc92…・Aave 系 0xcb0620… | 0xb5371bbe…・0x1e07dce9…・0x0189347e… | 0x95d895c0…・0x6a5b4fa4…・0x85ad7a9b…・0x0fdd82cf… | +6.8〜26.9 | 同じブロック | bsc Morpho 0x8f73b65b… フラッシュ → v3 1〜4 段（0x0189347e は自己資金＋v3 1 本） | ガスだけ／76 USDT | 型あり（targets に bsc）、limits に bsc 無し | earners/2026-12-17-bsc-aave-0xb5371bbe-0x1e07dce9-0x0189347e.md |
| 4 | ethereum | Spark 0xc13e21b6… | 0x7479c249… | 0x54b6a406…（2 件） | +57.9 | 同じブロック | Morpho フラッシュ → v3 3 段 | ガスだけ | 型あり（targets に spark）、Ethereum は max_gas_gwei 0 | earners/2026-12-17-ethereum-spark-0x7479c249.md |
| 5 | bsc・sei・avalanche（＋celo・polygon のバックラン） | 多数 | 送信者 0x1d917a87… | 0x6a5b4fa4…・0xef6c0ce7…・0xf86a7238… | +21.3（bsc）、他は 1 セント | 同じブロック／>300 秒 | チェーンごとに別の契約 | ガスだけ | bsc のみ型あり | earners/2026-12-17-multichain-sender-0x1d917a87.md |
| 6 | base | Compound v2 フォーク 4 市場 | 0x6039b010… | 0x354399cd… ほか | +0.008〜0.009 | >300 秒 | Morpho フラッシュ → v3 1〜2 段 | ガスだけ | 無い（額が小さく不要） | earners/2026-12-17-base-comp2-0x6039b010.md |

ノートにしなかったもの（額が小さい・まねにくい）：
- ethereum Aave v3 の 0x22330d95…（0x79e1ec52…、返済 USDT 約 3,580 万、WETH 273 枚が残る、サーバー算出 +143 万ドル）・0x01478c02…（0x15ebf7bd…、+60 万ドル、v3・v2 8 段）。大口の同じブロック。元手・速さで私たちは取れない。額が大きすぎるので価格の確かめが要る（price_suspect は 0）。
- ink Aave v3 の 0xd1846b21…・0x7f0f013f…・0x0b1a693f…（+0.9〜4.1）：どれも共通の清算契約 0x3efbabe0…（selector 0x4317ca01）を通る。14:05 のノートの「共通の清算契約」と同じ形。
- avalanche Aave v2 0x988a2540…（0xf3f69017…、+0.40、フラッシュ無し・v2 1 本）、soneium Aave v3 0xe16219bc…（0x27629005…、+0.475、selector 0x00000000）、mantle 0xeeddb5eb…（+0.10）、manta Compound フォーク 0xeaae8acf…（+0.07、Uniswap v3 フラッシュ）、bob 0x9b64f103…（+0.05、>300 秒）。

## 結論
- 仮説 1：正しい。同じブロックの中〜大口で、ノートの無かった清算者が 5 者（hyperevm 283、ethereum Aave v2 176、Spark 58、bsc 27・21・7 ドル）いた。どれも**フラッシュ（多くは Morpho）＋ v3 の多段スワップ**で、元手はガスだけ。速さ勝負。
- 仮説 2：一部正しい。bsc Aave v3 と Spark は liq_flash_l2 の targets.json にすでにある。本番に出せないのは limits.yaml（bsc が無い、Ethereum は 0 gwei）のため＝オーナー判断。HyperLend と Aave v2 ethereum は型の設定 1 行で足せる見込み（Aave v3 フォーク／v2 は関数が同じ liquidationCall）。
- 仮説 3：正しい。0x1d917a87… は celo・polygon のバックランの送信者で、bsc・sei・avalanche の清算にも出ている。ただし清算で額があるのは bsc の 1 件だけ。
- 資金のあるチェーン（Base・Arbitrum・Polygon）では、今回の新しい稼ぎ手は**base の塵（0x6039b010）だけ**。Arbitrum・Polygon には新しい清算者がいなかった（aave_arbitrum の新顔 0xa88f8efb…・0x0733d90d… は +0.002〜0.003 ドル）。
- 限界：受領書を自分で読み直していない（サーバー測定を写した）。

## 次に作る 5 つ（作り手に渡す「まねる相手」）
1. **HyperLend（hyperevm）の paper**：Aave v3 フォークの型に Pool 0x00a89d7a5a02160f20150ebea7a2b5e4879a1a8b を 1 行。まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b、証拠 0xf1ee11ded1ed937542b1b79e2bdb27682b5c7d8b65c5c53a7255804ebc4febd3（+283.11）。フラッシュの借り元は hyperevm の Morpho 0x68e37de8d93d3496ae143f2e900490f6280c57cd。資金チェーン外（本番はオーナー判断）。quantdesk に無い。
2. **bsc Aave v3 の liq_flash_l2 設定で won_race を測る**：フラッシュの借り元に bsc の Morpho 0x8f73b65b4caaf64fba2af91cc5d4a2a1318e5d8c、ルートに v3 0x172fcd41e0… を入れる。まねる相手 0xb5371bbee27bc185c1666c332a0e1c8bdba44620（0x95d895c0…、+26.85）・0x1e07dce9…（+21.31）。資金チェーン外・limits に bsc 無し。型はある。
3. **Aave v2 ethereum の paper**：LendingPool 0x7d2768de32b0b80b7a3454c06bdac94a69ddc7a9。まねる相手 0x4a29b28325dd152b4712bb817e960239644886c8（0x9f20ab43…、+175.9）。curve を含む換金ルートが要る。Ethereum は max_gas_gwei 0。quantdesk に無い。
4. **Spark の paper で won_race**：targets の ethereum@spark_ethereum。まねる相手 0x7479c2490f96d05b37751bd3b95ce7a991409739（0x54b6a406…、+57.9）と自己資金型 0x5ec72d01…（+75.35）。型はある。
5. **base の Compound v2 フォーク塵の記録だけ**（0x6039b010…）：作らない。「base のガスなら 1 セントでもプラス」の証拠として、fb_liq_moonwell_base の最小額の判断に使う。資金チェーン内。

Base・Arbitrum・Polygon で今すぐ作れる新しいものは今回は無い。14:05 の上位（sei・gnosis の遅い自己資金清算、Mantle の Aave、Morpho の担保保持）がそのまま優先。

後で測る値：hyperlend・aave2_ethereum・spark・bsc の paper の sim_ok・sim_positive・won_race/lost_race。前の値＝今日の表：hyperlend 283.1・aave2_ethereum 176.1・spark 133.3・aave_bsc 55.0 ドル/24h。
