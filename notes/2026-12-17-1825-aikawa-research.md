# 12-17 18:25 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい稼ぎ手の発見なし。** 表の外の 2 つ（Silo v2・Felix）は規模を読んで「今は作らない」と決めた。

## 仮説
1. wiki の表が 17:45 のあと更新されて（09:15 UTC のコミット）いれば、新顔の清算者がいる。
2. Silo v2（Sonic が主、Arbitrum にもある）は表に無いので、まねられる清算者がいる。
3. Felix（HyperEVM の Liquity v2 フォーク、上位 5 の 5 位）は Nerite より大きく、Trove 清算で稼げる規模がある。

## 測定
- **サーバー測定（wiki status/markets.json、12-17 09:15 UTC コミット、90 市場・19 チェーン）**：net_usd 0.03 ドル超の証拠で、清算者の先頭 10 文字が notes に無いものは **0 件**。
- **読んだ（公開ページ、12-17）**：
  - DefiLlama silo-v2：TVL 146 万ドル（12-11 は 239 万）、Active Loans 197 万ドル。チェーン別 Sonic 127 万・Avalanche 12.1 万・Arbitrum 4.0 万・Ethereum 3.1 万。30 日の手数料 3,287 ドル。2026-04-03 に Arbitrum の soUSDC vault でオラクル操作の被害 35.9 万ドル。
  - sonicscan 0xf2d6030d269ebd8dc406bb95abc26aa9a68cbcff：SiloHookV2（liquidationCall・liquidationCallByDefaulting を持つ hook）。取引 0 件、2025-12-12 作成。清算者は名指しできず。〔ページの約 7 割は要約で読んだ〕
  - CoinDesk feUSD：総供給・時価総額 約 1,200 万ドル（12-17）、契約 0x02c6a2fa58cc01a18b8d9e00ea48d65e4df26c70（HyperEVM）。Liquity v2 の許可フォーク。
  - DEXTools の Felix 解説：清算は Stability Pool が吸収。ガス補償・清算者の取り分・アドレスの記載なし。
- 私（Opus）は受領書を読み直していない。

## 結論
- 仮説 1：外れ（新顔 0）。
- 仮説 2：外れ。Silo v2 の借入は全チェーンで約 200 万ドル、資金チェーンの Arbitrum は TVL 4 万ドル。清算者も名指しできず。**作らない。** 再開条件：Arbitrum または Base の Silo v2 TVL が 1,000 万ドルを超えたとき。
- 仮説 3：一部当たり。feUSD 約 1,200 万ドルは Nerite（約 2.4 万）の 500 倍。ただし清算者の取り分はガス補償だけで、稼ぎ手の受領書がまだ無い。5 位に残す（次はサーバーの research レーンで hyperevm の TroveManager の清算イベントを数え、送信者と補償額を読む）。

## 次に作る 5 つ（17:45 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c | Base | はい | 無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（feUSD 約 1,200 万ドル、稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

後で測る値：feUSD 総供給（今 約 1,200 万、12-17）、Silo v2 の TVL（今 146 万、12-17）。

## 出典
- https://defillama.com/protocol/silo-v2
- https://sonicscan.org/address/0xf2d6030d269ebd8dc406bb95abc26aa9a68cbcff
- https://www.coindesk.com/price/felix-feusd
- https://www.dextools.io/tutorials/what-is-felix-hyperliquid-feusd-lending-guide-2026
