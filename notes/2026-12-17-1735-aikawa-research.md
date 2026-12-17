# 12-17 17:35 あいかわさんと同じ方法での稼ぎ手調査（定期実行・手動起動）

**結論：新しい稼ぎ手の発見なし。** 17:30 から 5 分、wiki の表は同じ（12-17 08:30 UTC のコミット）。

## 仮説
1. 表の証拠の「送信者（EOA）」に、notes に無いものがいれば、新しい稼ぎ手かもしれない。
2. Nerite（Arbitrum）のアドレスとガス補償は github.com/NeriteOrg/nerite の README で読める。

## 測定
- **サーバー測定（wiki status/markets.json、90 市場）**：0.03 ドル超の証拠で、送信者・清算者の先頭 10 文字が notes に無いものは 30 件余り（17:30 のノートの「0 件」は清算者の契約で数えた値）。
  - ただし **清算者の契約は全部すでに notes にある**（0x1a19a7ef・0x583dcfef・0x08707932・0x5ec72d01・0x501fc87d・0x04be92e7・0xcb794305・0x5d294e25・0x3efbabe0・0x3a7a7c39・0xe279904b・0x139a46da など）。新しいのは同じ主体が回している送信者 EOA だけ（例：Base の 0x1a19a7ef が 0xeeacf719・0xd8637f7b・0x255435d3 から送る）。送信者の入れ替えは稼ぎ手の新顔ではない。
  - route の契約で notes に無いもの 2 つ：bsc 0xed84b332bc693b5dc86f84ec7622acc313f5c4ab（清算者 0x08707932 の別経路、comp2_bsc_0x334b3e、+0.12 ドル）、avalanche 0x9d1f6acd94e4b7e9fec321f2c4ea4653f51d4149（清算者 0x501fc87d の経路、comp2_avalanche_0xbeb5d4 +96.57・aave_avalanche +14.76）。どちらも既知の主体の部品。
  - aave_ethereum の net_usd 1,432,462・603,243 は値の誤り（価格の疑い）。使わない。
- **読んだ**：github.com/NeriteOrg/nerite の README（保存版 2026-11-11、中ほど約 6 万字は要約でしか読めず）。Liquity v2 の README の写しで、**アドレスは無い**。ガス補償は「0.0375 WETH + min(0.5% × 担保, 2 単位)」とあるが、これは本家の値の写しで、Nerite が「かなり下げた」値（hackmd）とは別かもしれない。清算ペナルティは「TBD for each branch」。
- 私（Opus）は受領書を読み直していない。

## 結論
- 仮説 1：外れ。表の新顔は既知の主体の送信者だけ。
- 仮説 2：外れ。README にアドレスなし。Nerite は 17:30 のとおり保留（次は nerite.org か repo の deployment の JSON、またはサーバーの research レーンでイベントを数える）。

## 次に作る 5 つ（17:30 から変更なし）
1. Nerite（Arbitrum、資金チェーン、quantdesk に無い）の清算の件数と補償額の測定。
2. Liquity v2 本家の Trove 清算の paper（Ethereum、本番は max_gas_gwei 0 でオーナー判断）。
3. HyperLend（hyperevm、資金チェーン外）の paper、まねる相手 0xe2d4f0d5…。
4. Base の Compound v2 フォークの遅い自己資金清算（資金チェーン、quantdesk に無い）、まねる相手 0xb8bca973…。
5. Felix（HyperEVM、資金チェーン外）の Trove 清算。
