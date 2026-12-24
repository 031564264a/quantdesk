# 「許可制」と閉じた清算は、今も許可制か（2026-12-25 04:51〜05:00 JST、scout-pc）

判定：**開いていたもの 0（残りの取れる形なし）**。道具 tools/scout_batch_gatecheck.py で毎回 2 分で読み直せる。

## 仮説
XDC の Silo V3 は、許可制の間にたまった清算が、役の入れ替えの 5 時間 48 分後に 1 者に 216 USDC で取られた（earners/xdc-0x328a23aa）。ほかの「許可制」で閉じた所にも、もう開いているものがあるかもしれない。

## 測定（公開 RPC、latest。無関係の番地から）
| 相手 | 読んだもの | 結果 |
|---|---|---|
| Lista Lending（bsc、Morpho の写し 0x8f73b65b4caaf64fba2af91cc5d4a2a1318e5d8c） | 市場 162 個（依頼の答えのログと直近のログ 3 区間から拾った分。全市場ではない）の isLiquidationWhitelist(市場, 無関係の番地) と、公開の窓口 0x882475d622c687b079f149b69a15683fcbecc6d9 の marketWhitelist(市場) | **162 個とも 0（閉じたまま）**。名簿は 3 者が 139 市場、残り 23 市場はほぼ 1 市場 1 契約（0x5f9038e8… の写し 14 個）。借金は大きい順に USD1/BTCB 3,897 万・lisUSD/slisBNB 2,004 万と 1,571 万・U/BTCB 841 万 |
| GMX V1 型の永久先物 | 調査の表の 118 チェーン・15,439 個の番地（498 個は読めず、うち 19 チェーンは全部読めない）に inPrivateLiquidationMode() | この型は 14 個。12 個は 1（許可制）。**0（誰でも）は bsc の Peaky Finance の 2 個だけ**：0xfd8c82a5eb07147ff49704b67c931ec7afd9ccea は建玉 0、0xb160c4070ba9183da27a66d53209eb2191df5bd7 は pEUR の買い 1 種類・合計 約 72 ドル分だけで、新しい建玉は止まっている（報酬 2 ドル）＝取る物が無い |
| Exactly（base、0x61edacb54aa8a689013682529df8914c87692e4b） | liquidate を無関係の番地で | NotAllowed(address) 0xfa5cd00f のまま |
| Avalon USDa（ethereum、0x3f390dd6ef69f68f9877aacc086856a200808693） | liquidate(address) | 0xe2517d3f（役が無い）のまま |
| Silo V3（ethereum、工場 0x1dab4a310447185144467076b116dac7aec3b48f。前の回まで「番号が読めず未確認」） | 3001〜3053 番の getDebtAssets | 借金があるのは 15 個。いちばん大きいのは 3022 番 1,126 USDC、次が 3030 番 0.00166 cbBTC と 3003 番 109 USDC＝**小さすぎて作らない** |

ほかに superloop（ethereum・etlk）の 3 個も 0 と答えたが、何を聞いても 0 を返す契約で、この型ではない（報酬 0・建玉 0）。

## 未確認
- Flare の Kinetic（Comptroller の番地がノートに無く、読み直していない）、Hex Bond（CashX、pls）、Boros・KiloEx、Lista の Ethereum 側（表の金庫 0xe4153eb0… は預かり 0・列 0 で、市場を拾えなかった）。
- Lista の残りの市場（作成のログは公開ノードで 24 区間中 3 区間しか読めなかった）。
