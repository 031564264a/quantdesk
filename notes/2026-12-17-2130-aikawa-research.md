# 12-17 21:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい発見なし。** 表（wiki status/markets.json、12-17 12:15 UTC 更新、88 市場・20 チェーン）に notes に無い清算契約は 0 件。表の外の gTrade（Gains Network）は読んだが、誰でも起動して報酬が出るのかが確かめられず、作らない。上位 5 の順番は 20:30 の回から変えない。

## 仮説
1. 20:30 の回の後の表の更新（12:15 UTC）に、notes にまだ無い清算契約がいる。
2. gTrade（Arbitrum・Base・Polygon の perps）の清算・TP/SL の起動は誰でもでき、起動料（trigger fee）が受け取れる。資金チェーンで作れる。

## 測定
- **サーバー測定（wiki status/markets.json）**：net_usd 0.03 ドル超の証拠で、清算契約の先頭 10 文字が notes に無いもの **0 件**。送信者（EOA）だけ新しいもの 13 件。どれも資金チェーンの外（ink 3 件 0.50〜4.05 ドル、bsc の 0x08707932… を呼ぶ 3 件 0.12〜3.21、mantle 2 件、avalanche 2 件、soneium・bob・manta 各 1 件、0.05〜0.40 ドル）。清算契約は既知なので新しい手口ではない。
- 私（Opus）は受領書を読み直していない（このセッションから公開 RPC には届かない。前回と同じ）。
- **読んだ（公開ページ、12-17）**
  - gTrade「How Orders Execute」：SL・TP・清算は「keeper bots」が起動する。値は Gains oracle network（独立した Chainlink ノード、3 ノード以上の答えを待つ）。清算は slippage の確かめ無し。Arbitrum 200 ブロック、Base・Polygon 30 ブロックの時間切れ。**keeper が誰でもなれるか、報酬はいくらかは書かれていない。** 契約アドレスの記載も無かった。
  - gTrade v9 の変更履歴：Values 構造体に triggerFeeCollateral が足された、とだけ。受け取り手の条件は読めない。
  - Floe（floe-labs の文書「Run a Liquidation Bot」）は app.gitbook.com への転送で読めなかった（回り込まない）。
  - Dune：アカウントが読み取り専用で実行できない。公開クエリ 1300427（Aave v3 Polygon の清算者の損益）は保存結果が無かった。

## 結論
- 仮説 1：外れ。新しい清算契約なし。
- 仮説 2：未確定。起動が値の取得（オラクルノードの答え）に結びついており、keeper が許可制の可能性がある。**実際に起動して受け取っている主体と受領書を見つけていないので作らない**（手法の原則：根拠が無いものは作らない）。次に見るなら、サーバーの topic0 走査で gTrade の清算イベントの tx.from と、起動料の受け取り先を数える。
- Floe：未確認。次の回で別の入口（Floe の公式サイト・GitHub）から読む。

## 次に作る 5 つ（20:30 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c | Base | はい | 無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

番外：fb_liq_aave2_polygon で同じ資産の借り手を優先（まねる相手 0xc13aa614、Polygon）。

## 出典
- https://docs.gains.trade/gains-leveraged-trading/how-orders-execute
- https://docs.gains.trade/developer/technical-reference/contracts/changelogs/v9-update
- https://floe-labs.gitbook.io/docs/advanced/run-liquidation-bot（読めず）
- https://dune.com/queries/1300427（保存結果なし）
