# 12-17 19:25 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：新しい稼ぎ手の発見なし。** 表の外の 2 つ（Curve LlamaLend・Dolomite）は読んだうえで「作らない」と決めた。表の中は、既知の清算契約が新しい送信者（EOA）から呼ばれているだけだった。

## 仮説
1. wiki の表（12-17 19:15 JST 更新）に、notes にまだ無い清算者がいる。今回は清算契約だけでなく送信者（sender）も照合する。
2. Curve LlamaLend の Arbitrum 市場（ARB-long など）は誰でもハード清算でき、まねられる規模がある。
3. Dolomite（Arbitrum）は清算の取り分が大きく（5%×市場ごとの割増）、資金チェーンで作れる。

## 測定
- **サーバー測定（wiki status/markets.json、12-17 10:15 UTC コミット、88 市場・19 チェーン）**
  - net_usd 0.03 ドル超の証拠で、**清算契約**の先頭 10 文字が notes に無いもの：**0 件**。
  - **送信者**が notes に無いもの：資金チェーン（Base・Arbitrum・Polygon）で 7 件。どれも清算契約は既知。
    | 市場 | 清算契約（既知） | 新しい送信者 | net_usd | 速さ | 元手 |
    |---|---|---|---|---|---|
    | aave2_polygon | 0x5d294e2558f1c610a563a0ec03c2160e5c0de413 | 0x3974f55783f443a86c7ccd58aaa64284ad996f61 | 15.96 | 同じブロック | 借りずに 1 swap（USDT 返済・USDC 担保） |
    | aave2_polygon | 同上 | 0x21c994e15a89749bdb595a3f923788d257931eb9 | 1.97 | 同じブロック | 同上（DAI 担保） |
    | comp2_base_0xedc817（清算者 20・24h 194 件） | 0x3a7a7c390320921dd9ca52505ff2e9226cb701b1 | 0xade84bf291f67c28aad54d355394815fc8655d4e | 0.62 | 5 分以上 | Morpho のフラッシュローン |
    | comp2_base_0x628ff6 | 0x04be92e75e8dc39e2baf565c6836a5d985c88093 | 0x11f8970743687ca22b188338ad67ec4d9967ecd8 | 0.14 | 5 分以上 | Morpho のフラッシュローン |
    | comp2_base_0xb682c8 | 0x139a46da68e88a43922d67eacffd71bc381be45a | 0x2353e0b1a543385564bb682fa8f4efb9c1179c01 | 0.11 | 60 秒以上 | 自己資金＋1 swap |
    | comp2_base_0x73902f | 同上 | 0x309a1fe787b9a5022921eac30d2d45cb3f65f901 | 0.05 | 5 分以上 | 自己資金＋1 swap |
    | aave_auto_arbitrum_0xef4a21 | 0xe279904ba0ad273c02eb096b33befcc96e31e2a6 | 0x767dc5344d38bba20bb81cdbb97aff5cc3fbcef1 | 0.09 | 5 分以上 | Balancer のフラッシュローン |
  - 資金チェーン以外の新しい送信者で大きいもの：comp2_bsc_0xfd5840 の 0x1b08d5a5…（132 ドル）、comp2_avalanche_0xbeb5d4 の 0x0537ae88…（96.6 ドル）、comp2_bsc_0x86ac39 の 0xc8f3f83b…（51.6 ドル）。いずれも同じブロック。
  - 私（Opus）は受領書を読み直していない（数字は表の net_usd のまま）。
- **読んだ（公開ページ、12-17）**
  - DefiLlama curve-llamalend（12-17 時点）：TVL 8,219 万ドル、うち Ethereum 8,161 万・**Arbitrum 52.6 万**。ハード清算の担保額 30 日 299 万ドル（Ethereum 298 万・**Arbitrum 1.19 万**）。2026-03-02 に Ethereum の sDOLA 市場で寄付攻撃の被害 24 万ドル。
  - Curve ガバナンス 10927：ARB-long・ARB-long2（Arbitrum）の liquidation discount を 8%→10%。Controller 0x76709bC0dA299Ab0234EEC51385E900922AE98f5・0xeCF99dE21c31eC75b4Fb97e980F9d084b1d8Da8f。清算者の名前は無い。
  - Curve の解説：ハード清算は誰でもでき、借り手の借金を返して残りの担保を受け取る（元手が要る。コールバックの記載は無し）。
  - Dolomite の文書（risk-management、後半は要約で読んだ）：罰金 5%×市場ごとの割増、2026-03 から罰金の 10% がプロトコルへ。**本番の清算者はホワイトリスト制（Discord で申請、承認は裁量）**。LiquidatorProxyV6 0x8564F36E53AC4f16A2C0B8449cf98d51C3438efD。
  - Dune の公開クエリ（Dolomite 4579695・4836845・4876147、Gearbox 3332897）は保存結果が無く読めなかった（アカウントは読み取り専用で再実行できない）。

## 結論
- 仮説 1：外れ（新しい清算契約 0）。新しい送信者は既知の運営者が EOA を増やしたもので、まねる相手は既存ノートと同じ。aave2_polygon の 0x5d294e25 は「借りずに自己資金＋1 swap、同じブロック、16 ドル」で、元手があれば Polygon で作れる形だが、すでに notes にある相手。
- 仮説 2：外れ。Arbitrum の LlamaLend は TVL 53 万ドル・30 日のハード清算 1.2 万ドルで小さすぎる。**作らない。** 再開条件：Arbitrum の LlamaLend TVL が 1,000 万ドルを超えたとき。
- 仮説 3：外れ。Dolomite の清算はホワイトリスト制で、誰でも参加できない。**作らない。** 再開条件：文書が permissionless に変わったとき。

## 次に作る 5 つ（18:25 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c（今回 0x139a46da… も同じ形で 60 秒〜5 分以上後に取っている） | Base | はい | 無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（feUSD 約 1,200 万ドル、稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

後で測る値：LlamaLend Arbitrum の TVL（今 52.6 万、12-17）、feUSD 総供給（今 約 1,200 万、12-17）、Silo v2 の TVL（今 146 万、12-17）。

## 出典
- https://defillama.com/protocol/curve-llamalend
- https://gov.curve.finance/t/modify-liquidation-discounts-in-llamalend-markets-crv-long-mainnet-and-arb-long-arbitrum/10927
- https://resources.curve.finance/llamalend/educational/liquidations
- https://docs.dolomite.io/risk-management
