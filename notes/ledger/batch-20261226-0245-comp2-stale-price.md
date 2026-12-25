# Compound v2 型の貸し借りで、値段の係の値がほかの貸し借りとずれている市場（2026-12-26 02:45 JST、scout-pc）

**結論：新しく清算できる場所は 0。** きっかけは KCC（earners/kcs-0xf0a9bfa8）の、4 年ぶりに更新された平均の値段で残りがふくらんだ清算。

- 測り方：台帳と利息の印の答え（scout-pc-20261226-0021-accrue-*）に出た預かり証の番地から本体をたどり、25 チェーン・82 本体・1,064 市場の値段・借金・現金を読んだ（道具 tools/scout_batch_comp2price.py、公開ノード）。同じ名前の通貨の中央値（ETH 1,568 ドル・BTC 49,309 ドル）と 10% 以上ずれ、200 ドル以上あるものを並べた。
- ドル以外の単位（ETH 建て・BNB 建てなど）の本体と、PulseChain の写し（別の値段の通貨）は、ずれて見えるだけなので外した。

| チェーン | 本体 | 係の値段（中央値） | 借金 | 引き出せる現金 | 判定 |
|---|---|---|---|---|---|
| metis | 0x798752c2cd661b3ea4b7a5b45041fa95ace3fc02（ノートに初めて） | WETH 2,205（1,568） | m.USDC 17,394・WETH 2.35 | WETH 0.055・Metis 4.5・m.USDC 0 | 担保を引き出せない ＝ 取れない |
| unichain | 0x086036b34689709cfae75dfc453846b744bd8dca | WETH 3,022（1,568） | WETH 0.19 | WETH 0.16・USDC 48・UNI 16 | 塵 |
| cro | 0xdd8c94211dd19155effbd57eab6d4e0de31a3b9e | WBTC 66,391・WETH 2,516 | USDC 13.4 万・WBTC 3.46・WETH 40 | USDC 1.0 万・USDT 7,247・WBTC 0.078 | 借り手の見本 250 人で、残りは合計 0.26 ドル ＝ 取り終わりの見込み（earners/cro-0x59c76ef8 の 12-26 の追記） |
| cro | 0xbc1f72e751de303ff545d2e348fef2e84d493645 | LINK・DOT・ATOM・SHIB などが 1.3〜7.5 倍 | 多い | ほぼ 0 | 取れない |
| manta | 0x9f53cd350c3ac49ce6ce673abff647e5fe79a3cc | STONE 2,386（1,652） | STONE 869 | STONE 34・WETH 5.7 | 既に見た所（fb_liq_comp2_manta_033f） |
| kava | 0x4804357ace69330524ceb18f2a647c3c162e1f95 | ETH 4,047（1,568） | USDC 34.7 万・ETH 4.6 | 橋の写しの ETH 62・USDT 3.8 万・DAI 1.9 万 | 既に見た所（kava-deadfork-sweep）。換金の道が無い |
| aurora | 0x817af6cfaf35bdc1a634d6cc94ee9e4c68369aeb | NEAR 2.218（ほかの係は 1.414。どちらが今の値段かは**未確認**） | NEAR 7,963 枚 | 足りる | 単位 fb_liq_comp2_old_aurora が見ている |

読めない：fantom・flow-mainnet・hyperevm・kaia-mainnet・katana・monad（本体の番地が取れない。0 件とは言えない）。平均の係を持つ本体を番地から見分ける方法はまだ無く、係の値段が「いま正しく、更新されると飛ぶ」ものは、この読み方では見えない。
