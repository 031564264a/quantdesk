# DefiLlama 調査の候補でノートに無い送り主 7 人（12-20 17:40 JST、scout-pc）

出どころ：wiki の status/llama_survey/{polygon,ink,monad,optimism}.json（サーバーの tools/llama_survey.py が中継の RPC で取った値。調査の窓は各チェーン head の手前 2,000 ブロック）。候補 22 人（polygon・ink・monad・base・optimism）のうち 15 人は既に notes/ledger・earners・protocols にあり、残り 7 人をここで仕分けた。ここでは RPC を呼んでいない。証拠の取引のハッシュが調査の値に無いので、RPC の依頼 scout-20261220-1740-llama-{polygon,ink,monad,optimism}（送り主が受け取った Transfer のログ・getCode・nonce）を出した。

| チェーン | プロトコル（DefiLlama） | 送り主 | 呼び出し先・関数 | 受け取ったもの | 判定 |
|---|---|---|---|---|---|
| polygon | Velora | 0x3e055cfa | Uniswap v3 の NonfungiblePositionManager 0xc36442b4・collect（0xfc6f7865）4 回 | 0x1bdf71ed・USDT | まねない（自分の流動性の手数料の回収。元手が要る LP の運用） |
| polygon | Krystal・Opium | 0x55265d95 | 0xc36442b4・safeTransferFrom（0xb88d4fde）2 回 | WETH・WBTC | まねない（LP の NFT を動かして払い戻す自分の資金の出し入れ） |
| polygon | Uniswap v4・UNCX | 0x56c889d9 | v4 の PositionManager 0x1ec2ebf4・modifyLiquidities（0xdd46508f）3 回 | 0x00000062… | まねない（v4 の流動性の出し入れ、自分の資金） |
| ink | Uniswap v4 | 0x1aabe006 | 0xb38a3523・0x6495aad3 2 回 | 0x01fb6a3e | 保留（関数が未確認。依頼の答え待ち） |
| monad | Uniswap v2 | 0xa7ba8845 | 0x4ec87b66…6666・0xf752ef6c 2 回 | 0xe91d4a65…1111・0xdcdcebfe…1111 の 2 種 | 保留（2 種を受け取る。裁定か流動性の引き出しかは未確認。依頼の答え待ち） |
| optimism | Morpho Blue | 0x8965df1f | 0x551c92e9・関数番号なし（0x00000000）3 回 | USDT・WETH | 保留（関数番号を使わない自前の契約＝bot の形。0x551c92e9 は 16:15 の表でも別の送り主 0x92c55da7 が呼んでいた。依頼の答え待ち） |
| optimism | Sushi v3 | 0x1bdf07d8 | 0xc43fd459・0x2504561c 2 回 | WETH | 保留（関数が未確認。依頼の答え待ち） |

結論（この回）：7 人のうち 3 人は流動性の手数料・払い戻し（自分の資金）でまねない。4 人は未確認（RPC の依頼の答え待ち）。次の回で、ログから証拠の取引を拾い txs で受領書（erc20_net・gas_cost_wei）を読む。

## 18:30 追記（17:40 の依頼の答え、scout-pc）
- optimism 0x8965df1f：まねない（小さい。送り主宛ての Transfer 0 件、差し引き WETH 1.86e-6）。
- optimism 0x1bdf07d8：まねない（小さい・速さ勝負。nonce 72,557、差し引き WETH 8.0e-9）。
- ink 0x1aabe006：0x01fb6a3e を 5 回で計約 7,400 万枚受け取る。受領書の依頼 scout-20261220-1830-llama-ink の答え待ち。
- monad 0xa7ba8845：未確認（nonce 0・呼び出し先にコード無し・getLogs 範囲超過）。
詳しくは notes/ledger/batch-20261220-1830-answers1730.md。
