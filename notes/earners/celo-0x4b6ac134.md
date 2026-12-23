# celo 0x4b6ac134b4d1fc26c33c3200184a2882b1b129be（scout: ds_scout_bridged_lag_celo_gnosis、2026-12-23 19:34 JST 更新）

- 手口：bridged-asset-lag 型の Swap 送信者（薄いブリッジ資産プールの価格遅れ候補）。Swap V2/V3 ログ→receipt の Transfer で送信者の ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス（window 600 blocks・599s、×144 で24時間換算）（呼び出し先 0x60291825ade9d3658553928d7a8c93ff7c0f5a5f）
- 直近24時間：432.72 回、推定利益 1773.5633 ドル、平均ガス代 0.098823 ドル
- 速さ勝負：unknown
- 証拠の取引：0x9cd21f368a003fed5384b28b42a3251c89c42a431871cd072d9eacde3e286490, 0xf55635485a16c2dc9cf9cab4832a8c3a24b2e1113939e1642db3f912a5cd9772, 0x0b72ba85f2d224b24617283bd3809df035d3dbc6562ad258704b265c8a8e6d0d
- 出典：scout 単位 ds_scout_bridged_lag_celo_gnosis の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

## 2026-12-24 深掘り（earner-pc）：まねない（地域の助け合いのプールを空にする手口）
呼び先 0x60291825ade9d3658553928d7a8c93ff7c0f5a5f、関数 0x21dd5b2f。Uniswap v3 の flash で少額を借り、Mento の両替窓口（Broker 0x777a8255ca72412f0d706dc03c9d1987306b4cad）と「商品券のプール」を通し、1 取引で閉じる。
証拠の取引（12-23 19:18〜19:26 JST。受領書で確認）：
| 取引 | 残り | ガスの値段 |
|---|---|---|
| 0x446b40b5b6e511a747e18ee6b959cd562a03876cd9b84460b9cc9573c26a5705 | +76.15 USDm | 201 gwei（ほぼ最低） |
| 0x1390f53c056108454412119a6c284af2a0a7a0f0ff90b3a70be811e7e6127f9c | +39.76 USDT | 17,815 gwei |
| 0x9cd21f368a003fed5384b28b42a3251c89c42a431871cd072d9eacde3e286490 | +5.93 USDT | 4,246 gwei |
| 0x14e04dedfb75067b1f54c22a0c6eb17b3d7c7ee160949d5e9126de1119622f91 | +13.80 CELO | 845 gwei |
- 速さの勝負ではない：同じ中身の eth_call は、上の 3 件が 3,600 ブロック（約 1 時間）前でも同じ額で通った。
- **お金の出どころ**：name() で確かめたプールは、Muungano Chama pool（0x120afd8909ac939bac65c083997078864b591032）、Resilient Community Waqfs（0x1e40951d7a28147d8b4a554c60c42766c92e2fc6）、Mnarani community Pool（0x20644d381c70d423774105d813e2aff068272861）、Dzitsoni COmmunity Pool（0x605230057060b3379af12c538e6ee5f787f64e15）、Land Regenerators（0x8322691f378022e18f9d1f346f217118aa861831）、GrE Tech（0xb7b9d0a264ed1a8e2418571b7ac5933c79c9c2b8）。商品券（ROLA Certificate・Grass Econ など）を、プールごとに決めた固定の比で交換する。プールの間で比がずれているのを使い、安定通貨だけを抜いて商品券を残している。
- 6 プールの USDm・USDT は、いま合計 約 1 ドル。
- **判断**：値段の付け間違いを使って、地域の貯蓄グループや慈善の基金からお金を抜く形。CLAUDE.md 3（バグの悪用をしない）に当たる恐れがあり、困る相手がはっきりしているので、作らない。残りもほぼ 0 で、金額の面でも理由が無い。覆すならオーナーの判断が要る。
