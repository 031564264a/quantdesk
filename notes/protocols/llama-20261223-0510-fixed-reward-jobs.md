# DefiLlama の候補なし 5 プロトコルを「呼ぶだけで決まった報酬が出る・決まった額で買い取る」の目で見る（2026-12-23 05:08 JST、scout-pc）

- 並べ方：全チェーンの調査の表（16,995 行、EVM で読めるもの 5,722 名）から、名前がノートに一度も出てこない TVL 3 万ドル以上の 757 名を並べ、種類で選んだ。earner_candidates のある名前は全部ノートに出てくる（Reservoir Protocol 2 件・Flying Tulip 1 件だけ名前が無い＝下の「残り」）。TVL は DefiLlama の値（読んだ数字）。

| プロトコル | チェーン・TVL（ドル） | 調査の理由 | 誰が・何を・いくら（測った数字） | 判定 |
|---|---|---|---|---|
| Index Coop（レバレッジ指数の ripcord） | ethereum 667 万・arbitrum 9 万・base 6 万 | candidates・no_logs | 直近 60 日で 5 回・約 0.22 ETH。0xf6b842b4 が Ethereum の 3 回を独りで。1 回は 108 秒残っていた | **取り手あり・作る候補**（earners/2026-12-23-index-coop-ripcord） |
| Berachain の報酬手数料の買い取り（0x1984Baf6） | berachain（表の外） | — | 5.2 日で 47 回、5 者、全員で +20.98 BERA（1 日 約 0.25 ドル）、2〜4 秒 | 取り手あり・まねない（earners/2026-12-23-berachain-incentives-fee-auction） |
| Sky（旧 Maker）の競売 | ethereum（表の外） | — | 23 回で報酬 6,995 USDS。最初のブロックで取られ、残りは 2〜12% | 取り手あり・まねない（earners/2026-12-23-ethereum-sky-clipper-kick-take） |
| Reserve の RToken の DutchTrade | ethereum 3,188 万（指数と合算） | no_candidate | 41 日で 198 件、8 者以上、残り 0〜1.5 ドル、同じブロック | 取り手あり・まねない（earners/2026-12-23-ethereum-reserve-dutchtrade） |
| Set Protocol | ethereum 765 万 | no_candidate | Index Coop と同じ形の契約を探した：11 トークンのうち報酬の口があるのは Index Coop の 3 つだけ | 取れない（報酬の口が無い） |

- 残り（この回では見ていない）：Reservoir Protocol・Flying Tulip（候補あり）、StakeWise V3・Yield Basis・Twyne・Capyfi・40 Acres・Veno（種類は合うが番地か報酬の仕組みを読んでいない）。
