# 12-24 19:45 JST：Synthetix V3 の Perps（清算の報酬）と、調査の表で候補つき・ノートに無い 1 行（scout-fable-pc）

## 仮説
てこ付きの建玉の清算には呼んだ人への報酬がある（USDN で当たった）。Synthetix V3 の PerpsMarket（liquidate・liquidateFlagged。値段の証明を自分で付ける形）は notes・bots に一度も出ていない（PerpsMarket・liquidateFlagged・flagPosition で 0 件）。動いていれば、速さより「証明を付けられるか」の勝負になる。

## 測定（tools/rpc_quick.py、公開 RPC。測った値）
| チェーン | 契約 | 読んだもの | 結果 |
|---|---|---|---|
| base | PerpsMarketProxy 0x0A2AF931eFFd34b81ebcc57E3d3c9B1E1dE1C9Ce（eth_getCode あり） | eth_getLogs、ブロック 74,532,698〜74,592,697（60,000 ブロック・約 33 時間、番地だけで絞る） | **0 件** |
| base | CoreProxy 0x32C222A9A159782aFD7529c87FA34b96CA72C696 | eth_getLogs、74,552,697〜74,592,697（約 22 時間） | **0 件** |
| base | （読みの確かめ）WETH 0x4200…0006 | 同じ形で 3 ブロック | 26 件（ノードは答えている） |
| arbitrum | PerpsMarketProxy 0xd762960c31210Cf1bDf75b06A5192d395EEDC659（eth_getCode あり） | eth_getLogs、535,960,685〜536,259,693（299,008 ブロック・約 21 時間。2 つのノードが同じ答え） | **0 件** |

## 結論
- **取れない（動いていない）**。base は 33 時間、注文・決済・清算・値段の更新のどの印も 1 件も無い。arbitrum も 約 21 時間 0 件。建玉が無ければ清算も無い。単位は作らない。
- Optimism の古い PerpsV2（flagPosition。市場ごとに契約が分かれる）は番地を確かめていないので未確認。
- 見ていない軸に 1 行足した（coverage_axes）。次に見るなら、動いている建玉の仕組み（調査の表の Derivatives で TVL のある行）を、清算の印でなく「口座の一覧 → 健全度」で読む。

## 調査の表（llama_survey）で、候補つき・名前が notes/protocols に無い行：1 行
| チェーン | プロトコル | 表の理由 | サーバーが読んだ相手 | 判定 |
|---|---|---|---|---|
| robinhood | StonkBrokers Smart LP（Liquidity Manager、TVL の欄 0） | candidates | 0x2b247f27b23464e19b9311a10f665968705b00bb → 0x73991a25c818bf1f1128deaab1492d45638de0d3（NonfungiblePositionManager の型）、関数 0xfc6f7865（collect）2 回・0xac9650d8（multicall）2 回。受け取り 3 トークン | **取れない**（自分の LP の手数料の受け取り＝own_funds。受領書は読んでいない。サーバーの表の値） |

候補つきの行は全チェーンで 351 行、うち名前がノートに無いのはこの 1 行だけだった（index.json：chains_done_this_round 505／612、tvl_share_done 1.0、protocols_with_candidates 171）。
