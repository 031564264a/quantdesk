# DefiLlama：番地がノートに無い行の 2 回目と、名前が一度も出てこない仕組み（2026-12-23 14:35 JST、scout-pc）

index.json：chains_done_this_round 299／376、tvl_share_done 1.0、protocols_with_candidates 171、一覧の行 17,206。
番地が notes・bots・requests・config のどこにも無い行は 4,898（親と子を別に数えた。貸し借り 422、証拠金 131、CDP 94 ほか）。TVL の大きい順に読んだ。すべて公開ノードの eth_call・ログ・受領書。

| プロトコル | チェーン・TVL | 調査の理由 | 読んだもの | 判定 |
|---|---|---|---|---|
| **Yield Basis**（LEVAMM の裁定） | ethereum 4,810 万 | no_logs | 工場 0x370a449febb9411c95bf897021377fe0b7d100c0 の 11 市場。約 23 時間に 156 件 | 取り手あり・まねない（残りは 1 回 中央値 0.06 ドル。earners/2026-12-23-ethereum-yield-basis-levamm-arb） |
| **Curvance** | monad 1 億 2,403 万 | rpc_error | CentralRegistry 0x1310f352f1389969ece6741671c4b919523912ff の 31 市場・62 トークン。借金はほぼ同じ値動きの組（wsrUSD と AUSD・USDC、sMON・shMON と WMON、eBTC と WBTC）。値動きのある組で大きいのは WMON と AUSD・USDC の 2 市場だけ（借金は 2 つ合わせて 約 15 万ドル） | 保留（下の節）。清算の件数は依頼 scout-20261223-1420-curvance-crash-monad（12-05 の 10 時間） |
| Sigma Money（f(x) v2 の写し） | bsc 48 万 | no_logs | PoolManager 0x0a43ca87954ed1799b7b072f6e9d51d88cca600e。liquidate・rebalance・redeem・harvest の関数がある。直近の読めた 1 万ブロックでイベント 0 | 保留（小さい。誰でも呼べるかは未確認） |
| SynFutures V3 | base 220 万 | no_logs | Gate 0x208b443983d8bcc8578e9d86db23fba547071270 の 65 商品 | 保留。依頼 scout-20261223-1425-synfutures-crash-base |
| Morpho（Stable・Pharos・Citrea・MegaETH・Monad） | 3.73 億・1.75 億・615 万・52 万・1.05 億 | no_logs・rpc_error | MegaETH は始めからの清算が全部で 6 件だけ。ほかの 4 つは依頼 scout-20261223-1420-morpho-crash-* | MegaETH は取れない。ほかは答え待ち |

## 名前がノートに一度も出てこなかった仕組み（調査の表の外）
| 仕組み | 読んだもの | 判定 |
|---|---|---|
| **SSV Network の清算**（検証者の群れの残高が線を割ると、誰でも清算して残高をもらえる。割れる時刻は計算できる） | Ethereum 0xdd9bc35ae942ef0cfa76930954a156b3ff30a4e1。約 49 日（35 万ブロック）で 41 件、うち 29 件は持ち主が自分で閉じたもの。他人が取ったものは 1 件 0.386〜5.68 SSV（1 SSV は 約 0.0009 WETH）。最大 0x949d23454b1a58898e9ca21b81b8e0e4d480210fd20ed9ae04764cac015f7a54 で 0.00525 WETH（約 8 ドル） | まねない（全員・49 日で 約 15 ドル）。今の版は ETH 建てで、最低の残高が 0.000325 ETH |
| **0xSplits の分配**（呼んだ人に最大 10% の手数料を設定できる） | SplitMain 0x2ed6c4b5da6378c7897ac67ba9e43102feb694ee。Ethereum の約 2.8 日で 6 件、中身を読めた 5 件とも手数料の設定は 0%（呼んだ人は受取人本人）。optimism・polygon・gnosis は読んだ範囲で 0 件、arbitrum・base は読めていない | まねない |

## Curvance の大きい借金（14:34 に monad の公開ノードで読んだ値）
| 市場 | 担保 | 借金 | 担保 ÷ 借金 | 清算の線（collConfig） | 清算の取り分（liquidationConfig の 1 つ目） |
|---|---|---|---|---|---|
| 0x27a4fc8aa36d0ae896c85e8a34e80fa061e8b4c4 | wsrUSD 4,441 万ドル | USDC 4,217 万ドル | 1.053 | 1.03（貸せる上限は 95%） | 1.25% |
| 0x627a15859d09c1550e2934991aa95afc6896e3ef | wsrUSD 2,123 万ドル | AUSD 2,015 万ドル | 1.053 | 1.03 | 1.25% |
| 0xbc4cd7bbd8d38027a88838b88ba04561fa778c35 | eBTC（担保に入れた分は単位が合わず未確認） | WBTC 32.5 BTC | — | 1.10 | 7%。清算は止まっている（liquidationPaused の値が 2。ほかの市場は 1） |

- 線までの余りは 約 2.2%。借りる金利は年 5.3%（IRM の borrowRate を読んだ値、使われている割合 98%）。担保の wsrUSD の利回りは Monad の契約からは読めず**未確認**。利回りが 0% でも線に届くのは 約 5 か月先なので、急がない。市場全体の合計で見た値で、借り手ごとの割合は見ていない。
- 担保の wsrUSD は橋で渡ってきたトークンで、Monad の中でドルに戻す道を確かめていない。戻す道が無ければ 1 取引で終わらないので作れない。
- 見直す条件：この 2 市場の担保 ÷ 借金が 1.04 を切ったとき、または wsrUSD の値段が下がったとき。
