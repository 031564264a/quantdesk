# 12-17 17:20 あいかわさんと同じ方法での稼ぎ手調査（定期実行、オーナー指示 15:40「常時行なって」）

方法：notes/sources/aikawa-hibiki.md・notes/2026-12-16-1915-aikawa-same.md・notes/2026-12-17-1405-aikawa-research.md の通り。手口を考え出さない。プロトコルのイベント（清算）から稼いだ主体を見つける。前回（14:05・16:20）までに調べていない市場・プロトコルを優先した。

## 仮説
1. u_liq_missed の 24 時間の表には、16:20 以降もノートの無い清算者が残っている。
2. 表の外（u_liq_missed が見ていないプロトコル）に、元手の要らない稼ぎがある。候補：Liquity v2 系の Trove 清算（ガス補償）、Gearbox、Silo、Ajna、UniswapX の filler。

## 測定（どこから取ったか）
- **サーバー測定**：wiki status/markets.json（12-17 17:15 JST 頃の 24 時間）。90 市場・19 チェーン。証拠の清算者のうち、notes/ にアドレスの先頭 10 文字が無く 0.03 ドル超のものは **1 者だけ**（bsc 0xec647e18…、+0.53）。名前がノートに無い市場は約 50 あるが、額のあるもの（comp2_bsc_0x86ac39 +51.6、comp2_bsc_0x3d5e26 +3.2）は既知の BSC Liquidator 契約 0x08707932…、comp2_ethereum_0x6f95d4 +13.4 は既知の 0xcb794305…、comp2_base_0x628ff6 +28.7 は既知の 0xb8bca973…（sei の遅い自己資金清算者が base にも）。→ **表からの新しい稼ぎ手は塵だけ**。
- **読んだ**：docs.liquity.org（補償の式・アドレス）、Etherscan の Liquity v2 TroveManager 3 つのページ（保存版 11-30・12-15）、Nerite の紹介（Rocket Pool フォーラム・HackMD）。
- **読めなかった**：Dune の公開クエリ Gearbox 6684201・4078155、Silo 7403353 は保存結果が期限切れ（アカウントは読み取り専用で再実行できない）。UniswapX の filler 集中 7968618 は 2026-09-21 の保存結果だけ読めた。
- 私（Opus）は受領書を 1 件も読み直していない（砂場から RPC へ届かないのは前回と同じ）。

## 新しいノート
| # | チェーン | 市場 | 稼ぎ手 | 証拠 | 1 回の純益 | 速さ | 換金 | 元手 | quantdesk | ノート |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | ethereum（＋フォーク：Arbitrum Nerite・HyperEVM Felix ほか） | Liquity v2 TroveManager WETH・wstETH・rETH | 0x00000000…04fbf6（7 回）・0x3b802e5f…（6 回）・Bundler・MEV Bot ほか | 0x0ab8b84c…・0xd7462e33…・0x017410ca… | 決まりで 0.0375 WETH/Trove（約 75 ドル）＋担保 0.5% − ガス（受領書未確認） | 下落日に集中、同じブロックで競り合いあり | 受け取りは WETH・LST、スワップ不要 | **ガスだけ**（SP が借入を吸収） | **無い** | earners/2026-12-17-ethereum-liquity2-trove-liquidators.md |
| 2 | bsc | Aave 系 0xcb0620… | 0xec647e18… | 0xd7a86eeb… | +0.53 | 同じブロック | 自己資金＋v3 2 段 | 約 8 ドル | 型あり・limits に bsc 無し | earners/2026-12-17-bsc-aave-0xec647e18.md |

## 取れない・まねない記録（重複探索を防ぐ）
- **UniswapX の filler**（Dune 7968618、2025-09〜2026-09 の 30 日）：Arbitrum の Reactor 0xb274d5f4… の量の 88% を 1 者 0x225a38bc71102999dd13478bfabd7c4d53f2dc17 が埋める（3,135 件・6,447 万ドル）。Ethereum も同じ者が 74%。量は分かるが利益（受け取り − 支払い）は出ていない。在庫の元手と見積もり（RFQ）の基盤が要り、集中が強い。**作らない**。
- Gearbox・Silo・Ajna：公開クエリの保存結果が無く、稼ぎ手を特定できず。次はサーバーの research レーンで Liquidate イベントを読む。

## 結論
- 仮説 1：ほぼ外れ。表は 14:05・16:20 でほぼ掘り尽くした。新顔は bsc の +0.53 ドル 1 者だけ。
- 仮説 2：正しい（1 件）。**Liquity v2 の Trove 清算は元手不要で 1 件あたりの受け取りが大きい**（0.0375 WETH＋担保 0.5%）。ただし本家は 13 か月で 19 取引しかなく、急落の日だけ。稼ぎ手は 6 者ほどで、同じブロックの競り合いがある。
- 資金のあるチェーン（Base・Arbitrum・Polygon）では、**Arbitrum の Nerite（Liquity v2 フォーク、rETH・wstETH・ARB・COMP など）が同じ型で作れる見込み**。ただし Nerite は「ガス補償をかなり下げた」とあり、額・TroveManager のアドレス・清算の件数は未確認（docs.nerite.org・github.com/NeriteOrg/nerite は未読）。Base・Polygon には新しい候補なし。
- 限界：Liquity の利益は決まりから出した値で、受領書で確かめていない。サーバーの u_earner_verify で上の証拠ハッシュを読むこと。

## 次に作る 5 つ（作り手に渡す「まねる相手」）
1. **Liquity v2 フォークの Trove 清算の paper（Arbitrum の Nerite から）**：まず Nerite の TroveManager と CollateralRegistry を github.com/NeriteOrg/nerite で確かめ、Liquidation イベントの件数とガス補償の額を数える。まねる相手は本家の 0x000000000004fbf65b56ae13b507556c2c06bff5（証拠 0x0ab8b84c27b20e7fe06d76c7f4d571ec5f074c004cf2174dfa37795dcfc00c8b）。資金チェーン内。quantdesk に無い。
2. **Liquity v2 本家の Trove 清算の paper（won_race を測る）**：TroveManager WETH 0x7bcb64b2c9206a5b699ed43363f6f98d4776cf5a・wstETH 0xa2895d6a3bf110561dfe4b71ca539d84e1928b22・rETH 0xb2b2abeb5c357a234363ff5d180912d319e3e19e。まねる相手 0x3b802e5f90e55fe4751cca24697df6228627be19（0xd7462e33…）。Ethereum の本番は max_gas_gwei 0（オーナー判断）。
3. **Felix（HyperEVM、TVL 約 4,780 万ドル、DefiLlama）の Trove 清算**：同じ型。hyperevm は資金チェーン外。アドレスと補償額の確認から。
4. **HyperLend（hyperevm）の paper**（16:20 の 1 位を引き継ぐ）：Pool 0x00a89d7a5a02160f20150ebea7a2b5e4879a1a8b、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b。
5. **sei・base の Compound v2 フォークの遅い自己資金清算**（14:05 の 1 位を引き継ぐ）：0xb8bca97339555fae3fdc2f71fe9101ca70111b6c が今日は base の comp2_base_0x628ff6 でも +28.69 ドル（>300 秒、フラッシュ無し）。base は資金チェーン内。quantdesk に無い。

後で測る値：Nerite・Liquity 本家・Felix の「Liquidation イベントの件数／24h」と「1 件の受け取り（WETH）」。前の値＝本家 19 取引／約 13 か月（Etherscan 12-15 時点）。
