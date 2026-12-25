# 全チェーンの「予約された変更」の一覧と、担保の掛け目が下がった回（2026-12-25 22:33〜22:51 JST、scout-pc）

仮説：Moonwell のように「予約の時刻に自分で実行し、同じ取引で清算する」口は、ほかのプロトコルにもある。
測定 1：番地を絞らず、タイムロックの印 3 種（CallScheduled・QueueTransaction・OperationScheduled）を 54 チェーンで読んだ（道具 tools/scout_batch_timelocks.py、公開 RPC）。
測定 2：Compound v2 型の貸し借り 13 か所の markets() を約 60 日分・51 点で読み、下がった回を数えた（道具 tools/scout_batch_cfdrops.py）。

## 結果 1：予約 1,151 件、これから開くもの 436 件
- 読めたチェーン 45。1 区間も読めなかった：stable・pharos・cro・unichain・sei・etlk・citrea・soneium・somnia（**未確認**）。
- 読めた日数はチェーンでちがう：gnosis・linea・kava・zksync・pls 約 8 日、ethereum 約 5.6 日、optimism・sonic・scroll・mantle 約 3.8 日、avalanche 約 1.3 日、bsc 約 0.9 日、arbitrum 約 0.5 日、base 約 0.2 日（18/33 区間）。**arbitrum・base・bsc は予約の待ち時間より短いので、取りこぼしがある。**
- これから開く 436 件に、名前の分かる関数で清算の基準を下げるもの・償還の口を開くものは **0**。名前の分からない関数が多く、無いとは言い切れない。
- 目についたもの：

| いつ開くか（22:35 から） | チェーン | 宛先 | 中身 | 見立て |
|---|---|---|---|---|
| 約 46 時間後 | base | 0x3a6d41e0f9e906b4512cc134d17bf74c037e2071 ほか 4 つ（鍵 0xe56142552bfc6b73980cbbec0394088e06a6e489） | 約 208 件。178 個のコインの値段の元、setRouter・setCaller・setOracle | 始まる前の仕組みの設定とみられる（契約 0x3931611f の oracle() はまだ 0）。清算があるかは**未確認**。開いた後に見る |
| 約 47 時間後 | core | 0x92c4a50e742044530146c92c3b0ee7284c24bf5a | 1 コインの数字 6 個（25%・10%・20%・100% などに見える） | 金利の線とみられる（推測） |
| 約 51 時間後 | ethereum | Compound v3 の 28 件 | 前の回に読んだもの | 基準は下がらない |
| 約 49 時間後 | ethereum | 0x798576400f7d662961ba15c6b3f3d813447a26a6 | 12 件、入れ子の実行 | 橋の本体の更新とみられる（推測） |
| 約 8 時間後 | flr | 0x5b3bc27afa4fef5071ad61e5b50ff516231fbe25 | setPaused(false)・setLimit(PICO 0xec340a7d…, 5,000) | PICO（Pi Coin）の橋の口とみられる（推測）。残高 0＝見る理由が薄い |
| 1〜2 時間ごと | robinhood | 0x4aa54fa62bc8f6052fb4d3494a3fa79741bda14c | 1 時間ごとの木の根の更新（Fables の配り） | 配る相手が決まっている＝取れない |

## 結果 2：下がった回があったのは Moonwell だけ
| チェーン | 場所 | 市場 | 読めた点 | 下がった回 |
|---|---|---|---|---|
| base | Moonwell 0xfbb21d03 | 21 | 51/51 | **9**（earners/2026-12-25-governance-execute-and-liquidate） |
| flr | Kinetic 0x8041680f | 7 | 51/51 | 0 |
| zksync | Venus 0xdde4d098 | 9 | 51/51 | 0 |
| unichain | Venus 0xe22af1e6 | 7 | 51/51 | 0 |
| base | Venus 0x0c7973f9 | 5 | 51/51 | 0 |
| optimism | Venus 0x5593ff68 | 5 | 51/51 | 0 |
| ethereum | Compound v2 0x3d981921 | 20 | 37/51 | 0 |
| ethereum | Venus 0x687a01ec | 23 | 39/51 | 0 |
| ethereum | Flux 0x95af143a | 5 | 40/51 | 0 |
| bsc | Venus の別の池 0x94c1495c | 4 | 36/51 | 0 |
| avalanche | Benqi 0x486af395 | 15 | 30/51 | 0 |
| arbitrum | Venus 0x317c1a57 | 7 | 26/51 | 0 |
| bsc | Venus コア 0xfd36e2c2 | 55 | 17/51 | 0（読めた点だけ。earner-pc も 120 日で 0） |
- 点と点の間（1〜3 日）に下げて戻した場合は見えない。市場の数は同じ記号の 2 つを別に数えた。metis 0x3f2b7c60 は読めなかった。

## Base の Euler v2（前の回の宿題）
- 依頼 scout-20261225-2205-param-eulerliq-base2 と scout-20261225-2202-moonwell-gov-base は予算切れで 1 区間も読めず。清算の件数は**未確認のまま**。
- 代わりに金庫 12 個の借金を 30 日・31 点で読んだ：下げている間に借金はほぼ減らず（USDC の 0x4c1aeda9 は 41.8 万 → 46.0 万ドル、0xeef57677 は 0 → 9.7 万ドル、WETH の 0x859160db は 180 → 107）、下げた組を使う借り手が少なかったとみられる。追いかける理由は薄い。

## 結論
- 「実行 ＋ 清算」を続けて狙えるのは、いまのところ Moonwell（Base・Optimism）だけ。単位 fb_govexec_moonwell_multi（earner-pc）がある。
- 値段の付かない使い方：動いている単位の契約の設定が変わる前に気づける。1 日 1 回サーバーで回せば足りる（tools/scout_batch_timelocks.py は公開 RPC で約 4 分）。
