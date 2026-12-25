# 報酬の印の名前・第 2 集（70 個）で 17 チェーンの全ログを探した（2026-12-25 17:32 scout-fable-pc）

仮説：呼んだ人に取り分が出る仕組みは、番地を知らなくても印の名前（topic だけの eth_getLogs）で出る。前の集（80 個）に無い名前を足せば、ノートに無い仕組みが出る。
道具：`tools/scout_batch_reward_names.py`（集 reward2 を足した。途中まで読めた区間の中身も使うようにした）。読みは tools/rpc_quick.py（公開 RPC）。

## 測定
読めたログ **26,065 件・2,525,000 ブロック分**（17 チェーン。1 チェーン 60 万ブロックを頼み、公開 RPC の時間切れで読めたのは下の分だけ。unichain は 0＝未確認、blast は先頭が読めず未確認）。

| チェーン | 読めたブロック数 | ログ |
|---|---|---|
| arbitrum | 295,000 | 1,703 |
| optimism | 240,000 | 5,228 |
| linea | 295,000 | 941 |
| hyperevm・mantle | 265,000 ずつ | 221・207 |
| berachain | 245,000 | 283 |
| fantom | 190,000 | 109 |
| sonic | 140,000 | 49 |
| gnosis・scroll | 110,000 ずつ | 0・0 |
| avalanche | 95,000 | 217 |
| ethereum | 75,000 | 16,555 |
| base | 65,000 | 45 |
| bsc | 55,000 | 265 |
| polygon | 45,000 | 221 |
| celo | 35,000 | 21 |

ログの大半は LayerZero の送信の手数料の印（ExecutorFeePaid。報酬ではない）と、自分の報酬の受け取り（Rewarded・Refunded）。

## 仕分け（呼んだ人に出る形だけ）
| チェーン | 契約 | 印 | 回数 | 証拠の取引 | 1 回の額 | 判定 |
|---|---|---|---|---|---|---|
| arbitrum | Sperax の運用先 0xa503a325…・0x974993ee…・0xbceb4862… | HarvestIncentiveCollected | 7 本（3 取引） | 0x96a500c8284cd9dbd6cf1b89298831d8d4833f4516198a39ca4d72fd0c72c231 | 取引 1 本で手残り +0.0000296 ETH | まねない（小さい。ledger/arbitrum-0xf047a7df.md） |
| base | 0x84c5c84d74428dbc1de14fdec9f0610e71822d9c（GEB 型の仕事の契約。引数なしの 0xdbbb74d5 で償還の率を更新） | Rewarded | 4（約 18,007 ブロック＝10 時間おき） | 0x9289434e3cf14735c488de52b2d72e1563d1cdd04ff7d9edaaabb7a427cf3274 | 0.01（帳簿の中のコイン。金庫 0x70a2bc9e… → 呼んだ人 0xa2052f68…。ERC20 の出入りは無し）、ガス 0.00000108 ETH | まねない（1 回 0.01 コイン。引き出しの口と値段は読んでいない＝未確認） |
| optimism | 0xf4f18205…（HAI の OracleJob）・0xc256c3aa…（HAI の別の仕事、0x5eadae8e） | Rewarded | 1,774・3 | 0x96148dbee86e6006b209a5665ff91a641bc8e0c4c05715abe0449d65810f2c4d | 0.05 HAI・1 HAI（後者はガス 0.000224 ETH） | 既出（earners/2026-12-23-optimism-hai-keeper-jobs。取れない） |
| ethereum | 0xec504e40…・0xbe302608…（claim(address)）、0x4d44e699…（harvest(uint256)） | Rewarded | 2・2・4 | 0x36740db9b6af32061d2f48a9ba19569c0c857f00fcfd0983a39b2d6ffd719d97 | 自分の預けの報酬 | まねない（自分の資金） |
| bsc | 0x6b96b83f…（Tip）・0xe122b5a3…（Tipped） | Tip | 45・1 | 0x466551ded8a10004654553942d1fd5c5c09df2dfd57c140f57bfbde89cd95a72 | 作り手 0x4848489f… への払い（報酬ではない） | 対象外 |
| bsc | 0x907f9d44…・0x63d1eace… ほか 3 | MinerReward | 46 | 0xa421a3d6f55ed8a1fd2b016846a5d717038c63e5f85dd5b7a8e664686b7c13cb | 採掘ゲームの配布 | 対象外 |

## 結論
- 新しい名前 70 個のうち、呼んだ人への取り分として当たったのは HarvestIncentiveCollected（Sperax）と Rewarded（GEB 型の仕事）だけ。どちらも 1 回 0.03 ドル以下で、**まねる候補は 0**。
- 残りの 60 個あまりは、読めた範囲で 0 件。名前は推測なので「仕組みが無い」とは言えない。Ethereum・Base・BSC・Polygon は読めた範囲が 0.5〜3 日分と短い。

## 追記（17:50）：さらに 26 チェーン
同じ 70 個の名前で 1 チェーン 40 万ブロックを頼んだ。読めたのは合わせて **3,705,000 ブロック・ログ 10,779 件**（チェーン 読めたブロック数／ログ：abstract 300,000／3552、bob 75,000／0、core 290,000／344、cro 0／0、etlk 0／0、flr 290,000／502、fuse 280,000／1053、hemi 300,000／3312、ink 195,000／61、kaia-mainnet 120,000／28、katana 180,000／16、kava 260,000／673、manta 235,000／766、metis 60,000／0、mezo 95,000／0、mode 100,000／0、monad 40,000／1、plasma 235,000／144、pls 30,000／0、plume-mainnet 185,000／28、ronin 0／0、rsk 0／0、sei 0／0、soneium 0／0、xdc 200,000／151、zksync 235,000／148）。先頭のブロックが読めなかった 10 チェーン（taiko・telos・moonbeam・worldchain・zircuit・astar・lisk・iota-evm・swellchain・blast）は未確認。
- 当たり：LayerZero の ExecutorFeePaid のほかは **0 件**。呼んだ人への取り分の印は、この 26 チェーンの読めた範囲には出なかった。
