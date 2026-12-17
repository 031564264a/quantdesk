# 12-17 17:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行、オーナー指示 15:40「常時行なって」）

**結論：新しい稼ぎ手の発見なし。** 17:20 の調査から 10 分しかたっておらず、表に新顔がいなかった。表の外の 2 つ（Arbitrum の Nerite・Dolomite）を調べたが、稼ぎ手の名指し・受領書まで届かなかった。重複探索を防ぐために記録だけ残す。

## 仮説
1. u_liq_missed の表に、17:20 以降ノートの無い清算者が出ている。
2. 資金のあるチェーン（Arbitrum）で、表が見ていない Nerite（Liquity v2 フォーク）と Dolomite に、まねられる稼ぎ手がいる。

## 測定（どこから取ったか）
- **サーバー測定**：wiki status/markets.json（wiki の最新コミット 12-17 08:30 UTC）。90 市場。証拠の清算者・送信者のうち、notes/ の全文に先頭 10 文字が無く 0.03 ドル超のものは **0 件**。
- 資金チェーンの表の市場：base（aave・morpho・comp2 系 14）、arbitrum（aave・morpho・comp2 2・aave_auto 2）、polygon（aave・aave2・aave_auto 1）。**Nerite・Dolomite・Compound v3・Euler・Fluid・Silo は表に無い**（Compound v3・Euler・Fluid は 12-14 のノートで既出）。
- **読んだ**：
  - Dune 5482233「Nerite Trove Manager: Liquidations」の SQL：デコード表 `nerite_arbitrum.trovemanager_{weth,wsteth,reth,rseth,weeth,arb,comp,tbtc}_evt_liquidation`（担保 8 種、列は Liquity v2 と同じ `_boldGasCompensation`・`_collGasCompensation`）。保存結果は期限切れ（アカウントは読み取り専用で再実行不可）。5586533 ほか Avantgarde の Nerite 分析も期限切れ。
  - hackmd.io の Nerite と Liquity v2 の差分：「Significantly lowered gas compensation fee」（額の記載なし）。ActivePool に委任関数、Superfluid の追加。
  - Rocket Pool フォーラム（2025-12-22、第三者の投稿）：rETH は担保率 110% 未満で 5% のペナルティで清算、借入は Stability Pool が吸収。借入上限 2,500 万 USND。
  - neriteorg.github.io の risks ページ：清算・アドレスの記載なし。
  - docs.dolomite.io/risk-management（10-13 の確認日）：DolomiteMargin 0x6bd780e7fdf01d77e4d475c821f1e7ae05409072（Arbitrum）、清算ペナルティ 5%（市場ごとに上乗せあり）、手数料はペナルティの 10%。**「Production liquidators are currently whitelist-gated」**（Discord で申請、承認は裁量）〔ページ後半は要約で読んだ〕。期限切れポジションの強制清算あり。
- **読めなかった**：Dune の Dolomite 清算クエリ 4579695・4836845・4876147（保存結果が期限切れ）。docs.nerite.org・github.com/NeriteOrg/nerite（アドレスはここにあるはず、未読）。
- 私（Opus）は受領書を 1 件も読み直していない。

## 取れない・まねない記録（重複探索を防ぐ）
- **Dolomite（Arbitrum ほか）**：清算者がホワイトリスト制。私たちは参加できない。**作らない**（オーナーが申請する気なら別）。
- **arXiv 2602.12104「Liquidation Dynamics in DeFi and the Role of Transaction Fees」**：理論の論文。清算者のアドレス・件数・L2 の速さのデータは無い。稼ぎ手探しには使えない。

## 結論
- 仮説 1：外れ（新顔 0）。
- 仮説 2：Dolomite は外れ（ホワイトリスト）。Nerite は未決：清算は permissionless の Liquity v2 と同じ形で、Dune にデコード表がある。ただしガス補償は「かなり下げた」とあり、額・件数・稼ぎ手は未確認。**Nerite の判断は「サーバーの research レーンで Liquidation イベントを数え、`_boldGasCompensation`・`_collGasCompensation` を読む」まで保留。**

## 次に作る 5 つ（17:20 からの持ち越し、変更なし）
1. **Nerite（Arbitrum、資金チェーン内、quantdesk に無い）の清算の測定**：TroveManager のアドレスを github.com/NeriteOrg/nerite の deployment で確かめ、Liquidation イベントの件数／24h と 1 件の補償額を数える。額がガス代を上回れば paper。まねる相手は本家の 0x000000000004fbf65b56ae13b507556c2c06bff5。
2. **Liquity v2 本家の Trove 清算の paper（won_race を測る）**：Ethereum。本番は max_gas_gwei 0（オーナー判断）。
3. **HyperLend（hyperevm）の paper**：まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b（+283.11）。資金チェーン外。
4. **base の Compound v2 フォークの遅い自己資金清算**：0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（comp2_base_0x628ff6 +28.69、>300 秒）。資金チェーン内。quantdesk に無い。
5. **Felix（HyperEVM）の Trove 清算**：Liquity v2 と同じ型。資金チェーン外。

後で測る値：Nerite の「Liquidation 件数／24h」と「1 件の補償（USND・担保）」。前の値＝不明（今回読めず）。
