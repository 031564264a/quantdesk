# 12-18 03:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：表（markets.json）からの新しい発見なし。表の外では Ajna のオークション（遅い・taker は bond 不要）を新しい候補として 1 件記録。Dolomite は清算者が許可制なので作らない。** 上位 5 の順番は変えない。

## 仮説
1. 02:20 の回の後の表の更新（wiki status/markets.json、2026-12-17 18:15 UTC のコミット）に、notes・bots・agents に無い清算者がいる。
2. 表の外（まだ調べていない Ajna・Dolomite・Gearbox・LlamaLend）に、遅くて元手の小さい稼ぎがある。

## 測定
- サーバー測定の写し：markets.json 60 市場。net_usd 0.03 ドル超の証拠で、清算者の先頭 10 文字が notes・bots・agents に無いもの **0 件**（0xcb794305… comp2_ethereum_0x6f95d4 +12.02・+1.35 は 12-17 14:05 から既知、manta 0xeaae8acf… +0.07 も既知）。
- 読んだ数字（公開資料。受領書は測っていない）：
  - Ajna（Ethereum、2024-09 時点）：kicker 16 者・平均 +242 ドル、最大の 1 者 0x9ba7…（全アドレス未特定）+8,217 ドル。kick→最初の take 平均 約 6〜7 時間。詳細は notes/earners/2026-12-18-ethereum-ajna-kickers.md。
  - Dolomite：清算の取り分 5%（期限切れは 5 分で 0→5% に上がる）。ただし「本番の清算者は許可制（whitelist）」と文書の要約にある（原文は読み切れず）。DolomiteMargin（Arbitrum）0x6bd780e7fdf01d77e4d475c821f1e7ae05409072、LiquidatorProxyV6 0x8564F36E…。対応チェーン Ethereum・Arbitrum・Berachain・Mantle・X Layer（Base なし）。
  - Gearbox・LlamaLend：Dune の公開クエリ（1463354・3332897・3668989・4078155・6684201 ほか）は保存結果が無く、このアカウントは実行できない。稼ぎ手は特定できず。
- 届かなかった宛先：公開 RPC（mainnet.base.org）と api.llama.fi は砂場から接続拒否。回り込まない。

## 結論
- 仮説 1：外れ（3 回続けて新しい清算契約なし）。表の差分を毎時見る価値は低い。
- 仮説 2：一部当たり。Ajna の taker は「遅い（時間単位）・bond 不要・速さ勝負でない」ので quantdesk の形（遅い清算を拾う）に合う。ただし稼ぎ手の受領書は未確認、Base のプールは小さい。Dolomite は許可制なので**作らない**（取れない記録）。
- 次の回：サーバーの research レーンで Base の Ajna の Kick・Take イベントと、Arbitrum の Gearbox の LiquidateCreditAccount を読み、受領書で稼ぎ手を確かめる。

## 次に作る 5 つ（1〜5 は変更なし、詳細は notes/2026-12-18-0120-aikawa-research.md）
1. Base の Compound v2 型の遅い清算（0xb8bca973・0xceb3fe7e）— Base・資金あり・フラッシュ形は fb_liq_moonwell_base
2. Liquity v2 本家の Trove 清算 paper（0x000000000004fbf6…）— Ethereum・オーナー判断
3. HyperLend の paper（0xe2d4f0d5…）— HyperEVM・資金なし
4. Base Morpho の自己資金・直接呼び出し清算 — Base・資金あり・近いもの fb_morpho_hold_base
5. Felix の Trove 清算（稼ぎ手未特定）— HyperEVM・資金なし
- 次点（新）：Base の Ajna taker の paper（受領書での稼ぎ手確認が先）— Base・資金あり・quantdesk に無し。

## 取れない・まねない記録
- Dolomite の清算：許可制（whitelist）。作らない。

## 出典
- wiki status/markets.json（2026-12-17 18:15 UTC のコミット）
- https://blockanalitica.substack.com/p/ajna-liquidation-analysis
- https://docs.keeperhub.com/plugins/ajna
- https://github.com/EdNoepel/ajna-keeper
- https://docs.dolomite.io/risk-management
- https://hub.docker.com/r/dolomiteprotocol/liquidator
