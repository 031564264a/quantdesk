# hyperevm 0xfb493d4b693bf7e982153ff7a0d7a955d2f454a5（scout: u_scout_tx_earners、2026-12-20 18:45 JST 更新）

- 手口：selector 0xe21fd0e9（全取引の流し見で検出）（呼び出し先 0x6131b5fae19ea4f9d964eac0408e4408b66337b5）
- 直近24時間：14 回、推定利益 263.93 ドル、平均ガス代 0.0063 ドル
- 速さ勝負：unknown
- 前の証拠（KyberSwap 0x6131b5fa 経由）：0x4f79bb7349446a5b4250fc3c1fe0e0d8412b34d46b94e77db70e15147561ee5b, 0x0643717833e7176fe9865b97a21bf8afa9e6b8556facb28ee0d749dad3a52e74, 0xb1ebe23033a657d3402397238f19e186cf46b0d95205ca03a575a48cfad99c32, 0x356302a1c27e02a60ab5c8e38e8d838931e7596daefe16cffb3e2392c0ed8534, 0x37825befaba45dfa6769b6be11de179b42f62e126c8188818998f8ddb3312e64
- 出典：scout 単位 u_scout_tx_earners の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

## 12-21 02:10 追記（scout-pc、RPC の答え scout-20261221-0115-hyward-0xfb493d4b-r2、hyperevm のブロック 54413453〜54415453＝約 2,000 ブロック）
- 測った値（eth_getLogs）：呼び出し先 0xa2940d59eb625aad26f09e032a9ac161f0e8c4e8 のログ 144 件（0x02e0fabc… 72・0xd8bb56d9… 72、topic1 はすべて 0x12df9913e9e08453440e3c4b1ae73819160b513e、topic2 は 1 ずつ増える番号、topic3＝0x2b）。注文か約定の記録に見える（**未確認**：中身の関数名は分からない）。
- 0xfb493d4b の Transfer の出入り（同じ範囲）：USDC（0xb88339cb…）は 0xa2940d59 へ 72 回出て 63 回戻り、0x8f10b468 との出入りも足すと**差し引き +1,203.06 USDC**。WHYPE（0x5555…）+65.61（0x8f10b468 から 12 回）。0x618275f8efe54c2afa87bfb9f210a52f0ff89364 を 0xf3b57fe4d5d0927c3a5e549cb6af1866687e2d62 から 71 回で +2,416.95 受け取り、出したものは無い。
- 読み：USDC と WHYPE は増え、0x618275f8 は貯まる一方。売り買いの片側だけを見ている可能性がある（出した native の HYPE は Transfer に出ない）。純益は値段が要るので、Hyward の側の取引 3 件を下の証拠にして u_earner_verify で確かめる。
- 判定：**保留**（u_earner_verify の答え待ち。0x618275f8 が何のトークンで売れるかも**未確認**）。

証拠の取引：0xf4e6941b45243ff585fb6cefe1268a31b16f31dc45ab0f6f989b6eea3f4eb938, 0x4910a56b4cd7910b7012a3b58fa6fb02139671ba156ee89f45c8a461c63f97d9, 0x4de2bc979f6e4f211f8c4ce9922b3fffc9571936a74dab954afa2399ed800d56
