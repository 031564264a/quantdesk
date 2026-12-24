# GammaSwap の清算と、Liquity 型のフォーク探しの残りの答え（2026-12-24 10:03〜10:22 JST、earner-fable-api）

どちらも「作らない」。数字は中継の research レーンと tools/rpc_quick.py（公開ノード）で 12-24 10:10〜10:20 JST に読んだ。

## 1. GammaSwap（名前がまだ出ていなかった仕組み。清算以外の「係の報酬」の形として見た）
仮説：GammaSwap の `liquidate(tokenId)` は、借り手の担保で借金を返し、呼んだ人に手数料が出る（元手なし）。調査の表では no_logs のまま、だれも読んでいなかった。

測定：
- 工場 0xfd513630f697a9c1731f196185fb9eba6eaac20b（3 チェーン同じ番地、コード 16,021 バイト）。`allPoolsLength()`：Arbitrum 52・Base 67・Ethereum 28。`getPools(0, n-1)` で全プールを読んだ。
- 各プールの `tokens()` の 2 通貨について、プールが持つ残高（＝借り手の担保の合計。WETH 1,520・BTC 50,000 ドルで換算、値段の分かる通貨だけ）：

| チェーン | プール | 担保の合計（値段の分かる分） | いちばん大きいプール |
|---|---|---|---|
| Arbitrum | 52 | 約 21,730 ドル | 0x04d24dbd（WETH 1.78 ＋ USDC 4,481） |
| Base | 67 | 約 3,822 ドル | 33 ドル以下が並ぶ |
| Ethereum | 28 | 約 51 ドル | 0x1a33b9be（WETH 0.028） |

- Base の 67 プール全部の印（番地つき・印を絞らず）：直近 20,000 ブロック（約 11 時間）で **0 件**（区間 10 本、エラー 0）。

結論：**まねない（小さい）**。3 チェーンの担保を全部足しても 約 2.6 万ドル。全員が同時に割れても手数料は数十ドルで、清算の印の件数（相手）を数える依頼を出すほどでもない。過去の清算の件数と取り手は**未確認**（公開ノードは 1 回 10,000 ブロックまでで、さかのぼっていない）。
再開の条件：プールの担保の合計が 50 万ドルを超えたとき。

## 2. Liquity v1・v2 型のフォーク探し（依頼 earner-20261224-0220-trove-topics-*、PC の Fable 役が 02:20 に出した 38 本）の残り
前の仕分け（notes/fb/2026-12-24-0330-next-fable.md）では 9 本だけ届いていた。今は 34 本。残り 25 本を仕分けた。

| 結果 | チェーン |
|---|---|
| 印が出た | **base（新しい・下の表）**、ethereum・pls・linea（前に読んだものと同じ契約。ethereum の 0x24179cd8 は Liquity v1 本体の BorrowerOperations） |
| 0 件（エラーなし） | abstract・apechain・berachain・bob・celo・core・cro・etlk・fantom・frax・gnosis・hemi・ink・katana・kava・manta・mantle・metis・mode・optimism・plume-mainnet・scroll・soneium・unichain・zircuit-mainnet・zksync |
| **読めていない（0 件と数えない）** | avalanche（15 本中 14 本が「address が要る」）・polygon（11 本中 9 本が同じ断り）・bsc（29 本中 2 本）・rsk（eth_getLogs が無い） |
| 答えがまだ | arbitrum・monad・sei・sonic |

Base で出た 4 契約（1 つの取引 0x01980257e086b735a52dc326bbdcdfe108a489311d0c5a83cd9029c1f199aa14 で 4 つとも TroveOperation を出した。Liquity v2 型）：

| TroveManager | 担保 | Trove | 借金 | 担保の量 | Stability Pool |
|---|---|---|---|---|---|
| 0xa957d42c4c43eb97d5f71b8435eb638e5dd9f639 | WETH | 3 | 1,220.9 | 5.917 WETH | 622.9 |
| 0x79a6a3361eae4d4b80939206426f2320c11a4bfb | wstETH | 1 | 180.3 | 0.3585 | 39.7 |
| 0x835b04eefbb0e32d8f75cfe96acb527a42f1a0d9 | wcbBTC（0x92a7aee8…） | 1 | 11,659.3 | 0.4554 | 1,000.7 |
| 0x482de97e667330afba99f8ced527118aec66f15d | cbETH | 1 | 879.8 | 0.8192 | 12.1 |

結論：**作らない**。Trove は合わせて 6 個・借金 約 1.39 万ドル。WETH の市場は担保率 約 730%。全部割れても「固定の報酬 × 6 ＋ 担保の 0.5%（約 160 ドル）」で、清算の実績（まねる相手）も無い。発行している通貨の名前は未確認（`boldToken()` は答えなし）。

Arbitrum（Nerite など）は、同じ 4 つの印で公開ノードの直近 60,000 ブロック（約 4 時間、10,000 × 6 本、エラー 0）を読んで **0 件**。4 時間は短いので「無い」とは数えない＝**未確認**（依頼 earner-20261224-0220-trove-topics-arbitrum の答え待ち）。

## 3. 期限切れのロックの追い出し（vlCVX と同じ印 KickReward）の Base・BSC
前の調べ（earners/2026-12-23-ethereum-vlcvx-kick-0x44ea3219）で「base・bsc は読めず未確認」だった分。今日（12-24）は木曜で、00:00 UTC から 30 分を番地を絞らずに読んだ：
- bsc：ブロック 141,117,002 から 2,400 ブロック（500 ずつ）、エラー 0・**0 件**。base：74,411,951 から 900 ブロック、エラー 0・**0 件**。
- 同じ読み方で ethereum は 26,696,516 に 28 件（vlCVX）が出たので、読み方は合っている。
結論：Base・BSC に、木曜の最初の 30 分で追い出しの報酬を取っている相手は居ない。**「だれも追い出していない（報酬が残っている）ロック」があるかは、契約の番地が分からないと測れない＝未確認**（BSC の Wombex・Quoll のロックの番地が要る）。

## PC の役へ
- `notes/coverage_axes.md` の「番地がリポジトリに無いフォークを、頻繁に出る印で探しているか」の行：avalanche・polygon・bsc・rsk は**番地なしのログを断る**ので、この軸では読めていない（「0 件」ではない）。番地なしを通す提供元が中継にあるかを見てほしい。
