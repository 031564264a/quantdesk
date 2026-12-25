# research の単位の続き・レバレッジ農業の清算の測り直し（2026-12-25 12:03 JST、scout-fable-pc）

## research（止めた調査用の単位）
tools/scout_batch_research.py：research の単位 132 本（結果に取引なし 80 本）、拾った取引 363 件、まだ読んでいない取引 21 件（bsc 1・ethereum 15・linea 3・mantle 2）。
21 件は依頼にせず tools/scout_batch_quickrcpt.py（公開 RPC、受領書）で読んだ。**新しい候補 0。**

| 判定 | チェーン | 送り主 | 呼び出し先 | 件数 | 種類 | 差し引き（送り主＋宛先） | ガス(native) | 例の取引 |
|---|---|---|---|---|---|---|---|---|
| まねない（両替。既出 earners/bsc-0x0e331a29） | bsc | 0x0e331a29 | 0x663dc15d | 1 | swap | 0xbe9d1568 −0.116、USDT(0x8ac76a51) +17.96 | 1.98e-05 | 0x7546ed5b47… |
| まねない（CoW の決済＝solver の両替） | ethereum | 0x49406f6d・0x1b2e668d・0x5ed864e8・0x38e59dcc・0x0df73272 | 0x9008d19f | 8 | swap／flat | USDT +0.0196・+0.0019、DAI +0.000015、DAI +5.13／USDT −5.14、USDC +4.49／USDT −4.50、残り 0 | 1.7e-05〜1.2e-04 | 0x0354f97243… |
| まねない（増えない。ERC-4337 の束ね役） | ethereum | 0x4337…（5 者）・0x7b5cb95e | EntryPoint | 7 | flat | 0 | 1.1e-05〜2.1e-05 | 0x1c56c7a748… |
| まねない（LP の引き出し 0x02751cec＝自分の持ち分） | linea | 0xca0d8903・0xeab535f5・0xefbbe852 | 0x2abf4690 | 3 | 片側 | 0x77e73ec1 −1.2e10、0x17621186 +0.51〜0.68（6 桁）、0xe5d7c2a4 +0.0003 | 2.5e-05 | 0x053f35647f… |
| まねない（既出：12-19 13:25 のまとめ） | mantle | 0xefd516e9 | 0x0cc26940 | 1 | 片側 | WMNT +0.184 | 0.122 | 0x4337d40f52… |
| まねない（既出：12-20 03:40・12-25 05:33） | mantle | 0xdf4eeb1d | 0x9208b0db | 1 | loop | WMNT +0.850、ほか端数 | 0.613 | 0xa431c83f57… |

## 流し見の当たり
tools/scout_batch_hits.py --claim scout-fable-pc：scout-pc が同じ続きを 15 分以内に始めていたので、この回は任せて飛ばした（仕分け 0 件）。

## レバレッジ農業の位置の清算（Extra Finance、base の VaultPositionManager 0xf9cfb8a62f50e10adde5aa888b44cf01c5957055）
きっかけ：protocols/llama-20261223-1840-names-never-seen の「12-05 の半日に清算らしい印 24 件・1 件 3 ドル以下・だれでも呼べるかは未確認」のまま。14〜21 日で測り直す。
測った（公開 RPC・tools/rpc_quick.py、ブロック 74,881,920＝12-25 11:45 JST）：
- 直近 43 万ブロック（＝86,000 秒。Base は 1 ブロック 0.2 秒）の印：**0 件**（publicnode と pocket の 2 つで空を確かめた）。
- 21 日ぶん（39,000 ブロック × 232 区間）：**199 区間が断られ、読めたのは 33 区間だけ**。その中の印は 4 件（ブロック 66,856,517・66,912,224・66,974,860。0xca53688f… が 3、0x71a4b9cc… が 1）で、3 件とも 1 つ目の値が 10000＝持ち主が全部閉じた形（清算ではない見込み。受領書は古くて読めず **未確認**）。
- 依頼 scout-fable-20261225-1202-extrafi-base（番地つき・30 万ブロック × 30 本＝約 21 日）を出した。**未確認（RPC の依頼の答え待ち）**。
判定：**まねない のまま**（静かな日は 0 件。調査の表の預かりは OP Mainnet 51 万ドル・Berachain 4 ドル）。答えで 12-05 以外の日の清算の件数と相手だけ確かめる。

## 名前の突き合わせ（この回 約 230 個。notes/protocols・earners・ledger・fb で 2 件以下のものを 1 つずつ見た）
- 貸し借り（Tropykus・Keom・MachFi・Minterest・Aurelius・Sentiment v1・Rho Markets ほか）：どれも type_by_chain_skip か llama の表で「現金 0・担保率 0・名簿だけ」として閉じてあった。
- B.Protocol（安定プールが受け取った担保を割引で売る口＝BAMM）：調査の表では Arbitrum 1.1 万ドル・Polygon 98 ドル・Fantom 0＝**取れない（小さい）**。Ethereum の行はこの巡では表に無い（未確認）。
- tools/scout_batch_gatecheck.py（再開待ちの入口）：Exactly・Avalon・Homora v2（avalanche）・Beracana・Sovryn は **全部まだ閉じたまま**（12:00 JST）。
