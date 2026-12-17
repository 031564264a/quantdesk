# 12-17 20:30 あいかわさんと同じ方法での稼ぎ手調査（定期実行）

**結論：小さな新しい稼ぎ手 1 件（Polygon Aave v2 の同じ資産の清算 0xc13aa614、+0.33 ドル）。表の外の 3 つ（Synthetix perps v3・QiDao・Fraxlend）は読んだうえで今は作らない。** 上位 5 の順番は変えない。

## 仮説
1. wiki の表（11:15 UTC 更新、19:25 の回の後）に、notes にまだ無い清算契約がいる。
2. Synthetix perps v3（Base）の清算は誰でもでき、報酬が出る。
3. QiDao（Mai）・Fraxlend の Vault 清算は誰でもでき、取り分が大きい（5〜10%）。資金チェーンで作れる。

## 測定
- **サーバー測定（wiki status/markets.json、86 市場）**
  - net_usd 0.03 ドル超の証拠で、清算契約の先頭 10 文字が notes に無いもの：**1 件**。aave2_polygon の 0xc13aa614…（送信者 0x9fa4c496…）、Balancer フラッシュ、USDC.e 返済・USDC.e 担保で swap 無し、+0.33 ドル、同じブロック → [[2026-12-17-polygon-aave2-0xc13aa614-sameasset]]。
  - 送信者だけ新しいもの（清算契約は既知）：aave_ethereum 0xcea67d35…、comp2_bsc_0xfd5840 0x4129acea…（35.4 ドル）、aave_avalanche 0xc844bf02…（14.8）、comp2_ethereum_0x6f95d4 0xb2545592…（12.0）、ink 3 件（0.5〜4.1）、ほか 0.05〜3.2 ドルの 10 件。どれも資金チェーンの外。
  - aave_ethereum の 0x22330d95…（取引 0x79e1ec52…）は表で 143 万＋29 万ドルと出ているが、**同じ取引の 2 件の清算に同じ「残り」（WETH 273.65 枚）を両方に数えている（二重計上）**。本当の残りは WETH 273.65 枚の 1 回分。16:20 の回で既出・Ethereum の大口なので作らない。表の作り（u_liq_missed）で同じ取引の kept を事件ごとに割っていない点は、サーバー側の直す点としてここに書いておく（私は触らない）。
  - 私（Opus）は受領書を読み直していない。このセッションからは公開 RPC（polygon-rpc.com・publicnode）が接続拒否。
- **読んだ（公開ページ、12-17）**
  - SIP-391（Pyth Express Relay で Synthetix の清算）：Base、2024-06-05 作成、**Rejected「Perps v3 went into maintenance mode」**。perps v3 の keeper のページは中身の無い入口ページで、報酬は読めなかった。
  - Mai（QiDao）の文書：清算者は MAI を持って借金の 50% を返し、担保を受け取る。取り分は値動きのある担保 10%・安定資産 5%。返済時に 0.5% の手数料。担保はその場で受け取る。誰でもできるとは明記されていない。チェーン・アドレスの記載なし。
  - Fraxlend の技術文書：最大 LTV を超えたら「any user」が返済でき、清算料は既定 10%（liquidationFee()、配置時に固定）。元手で返済する。フラッシュ・swap 付きの清算関数の記載なし。
  - DefiLlama の Arbitrum の清算カテゴリ（12-17）：B.Protocol だけ、TVL 1.1 万ドル。清算可能額の数字は無い。

## 結論
- 仮説 1：当たり（小）。0xc13aa614 は「同じ資産の小口を Balancer フラッシュで swap 無しに取る」。quantdesk には fb_liq_aave2_polygon がすでにある。足すなら「debt == coll の借り手を先に試す」だけ。
- 仮説 2：外れ。Synthetix perps v3 は保守モードで、清算の新しい仕組みも却下。**作らない。** 再開条件：perps v3 の保守モードが終わったとき。
- 仮説 3：未確定。QiDao・Fraxlend とも手順は誰でもできそうだが、**実際に稼いでいる清算者のアドレスと受領書を今回見つけられなかった**（Dune は読み取り専用で実行できず、RPC に届かない）。根拠が無いので作らない。次の回でサーバーの topic0 走査（Fraxlend の Liquidate イベント、Arbitrum・Ethereum）か Dune の保存結果で清算者を探す。

## 次に作る 5 つ（19:25 から順番の変更なし）
| # | 何を | チェーン | 資金チェーンか | quantdesk にあるか |
|---|---|---|---|---|
| 1 | Base の Compound v2 フォークの遅い自己資金清算、まねる相手 0xb8bca97339555fae3fdc2f71fe9101ca70111b6c | Base | はい | 無い |
| 2 | Liquity v2 本家の Trove 清算の paper、まねる相手 0x000000000004fbf65b56ae13b507556c2c06bff5 | Ethereum | いいえ（max_gas_gwei 0、オーナー判断） | 無い |
| 3 | HyperLend の paper、まねる相手 0xe2d4f0d56a7c87f5a5d4e22195a680032d9ee07b | HyperEVM | いいえ | 無い |
| 4 | Base Morpho の自己資金・直接呼び出しの清算（notes/earners/2026-12-17-base-morpho-ownfunds.md） | Base | はい | 近いものあり（fb_morpho_hold_base・fast_morpho_base） |
| 5 | Felix の Trove 清算（稼ぎ手は未特定） | HyperEVM | いいえ | 無い |

番外（すぐ足せる小さな改良）：fb_liq_aave2_polygon で同じ資産の借り手を優先、まねる相手 0xc13aa614（Polygon、資金チェーン、既存 bot の中の話）。

## 出典
- https://sips.synthetix.io/sips/sip-391
- https://docs.synthetix.io/developer-docs/for-perp-integrators/perps-v3-keeper
- https://docs.mai.finance/liquidation
- https://frax-docs.pages.dev/protocol/subprotocols/fraxlend/technical
- https://defillama.com/protocols/liquidations/arbitrum
