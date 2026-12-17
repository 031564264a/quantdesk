# 12-17 17:45 あいかわさんと同じ方法での稼ぎ手調査（定期実行・手動起動）

**結論：新しい稼ぎ手の発見なし。ただし Nerite（Arbitrum）は規模が小さすぎるので「作らない」と決める（17:20 からの上位 1 位を外す）。**

## 仮説
1. wiki の表が 17:35 から更新されていれば、新顔の清算者がいる。
2. Nerite（Arbitrum の Liquity v2 フォーク）は、清算の補償で稼げるだけの規模がある。

## 測定
- **サーバー測定**：wiki の最新コミットは 12-17 08:30 UTC のまま（17:30・17:35 の調査と同じ表、90 市場）。新顔は調べ直していない（17:35 で 0 件）。
- **読んだ（公開ページ、12-17 08:40 UTC ごろ）**：
  - arbiscan の USND トークン 0x4ecf61a6c2fab8a047ceb3b3b263b401763e9d49：契約名 BoldToken（Liquity v2 の写し、EIP-1967 プロキシ）。**総供給 約 23,529 USND（約 2.36 万ドル）、保有者 550**。〔ページの約 3 割は要約で読んだ。送金の表は表示されず〕
  - pharos.watch の USND ページ（AI の下書き、2026-10-19 更新、データは 2026-05-10 で止まっている）：供給は「ピーク約 270 万ドルから 10 万ドル未満へ」。担保の内訳は tBTC 86.5%・rETH 10.2%・WETH 2.1%・wstETH 1.0%。rsETH の担保はハックで傷んだとの記載。TroveManager などのアドレス・ペナルティ・ガス補償の額は無い。
  - Dune：`nerite_arbitrum.trovemanager_*` のデコード表がある（アカウントが読み取り専用なので件数は数えられず）。
- 私（Opus）は受領書を読み直していない。

## 結論
- 仮説 1：外れ（表が更新されていない）。
- 仮説 2：**外れ**。借入の総額が約 2.4 万ドルしかない（読んだ値）。Liquity v2 の清算は Stability Pool が先に吸収し、清算する人の取り分はガス補償だけで、それも「かなり下げた」とある。全部の Trove が清算されても取り分はわずか。**Nerite は作らない。** 再開する条件：USND の供給が 100 万ドルを超えたとき。

## 次に作る 5 つ（Nerite を外して並べ直し）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（comp2_base_0x628ff6 +28.69、>300 秒） | Base | はい | 無い（fb_liq_moonwell_base は Moonwell だけ） |
| 2 | Liquity v2 本家の Trove 清算の paper（won_race を測る）、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（本番は max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b（+283.11） | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md、0xb0a7dec8 など） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base）。足すなら差分だけ確かめる |
| 5 | Felix の Trove 清算（Liquity v2 型） | HyperEVM | いいえ | 無い。Nerite と同じく先に供給額を確かめる |

後で測る値：USND の総供給（今 約 23,529、12-17）。

## 出典
- https://arbiscan.io/token/0x4ecf61a6c2fab8a047ceb3b3b263b401763e9d49
- https://pharos.watch/stablecoin/usnd-nerite/
