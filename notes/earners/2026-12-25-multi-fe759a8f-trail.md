# 0xfe759a8f… の足あと（pls の掃き取りの 1 人）：ほかのチェーンでは塵の裁定だけ（2026-12-25 05:00 JST、scout-pc）

判定：**まねない（1 件 0.01〜0.06 ドル）**。pls で 約 52 ドルを取った相手（earners/2026-12-25-pls-forkcopy-firm-silo-sweep）が、ほかのチェーンでも置き去りの市場を取っていないかを見た。

## 測定（tools/scout_batch_nonce_trail.py。送った回数の増えたブロックから取引を抜き、受領書を読む）
送信のあるチェーン：pls 311・ethereum 53・fuse 32・avalanche 31・arbitrum 17・plume 16・bsc 8・sonic 8・imx 6・polygon 5・cro 4 ほか。
| チェーン | 読めた取引 | 中身 | 1 件の残り |
|---|---|---|---|
| plume-mainnet | 16 件（全部） | 12-24 に契約 0x93ff6a54b58a198db72dac7b178f9d6524ffde18 を置き、Morpho（0x42b18785…）から USDC か pUSD を手数料なしで借りて回す。印の並びが同じ 14 件（中身まで読んだのは 1 件）は 0x3af7d19aaecf142c91ff1a8575a316807a0f611a（係の値段で native の PLUME を売る、貸し借りつきの小さな池。残高 約 114,000 PLUME ＝ 約 1,000 ドル）で PLUME を買い、DEX で売る。例 0x9df5d4aad2e3ac81a084aedf1a21724a0e874618b597223d7af87ffc0ed1f611：2.88 USDC → 317.17 PLUME、DEX で 2.88 USDC に戻すのに 314.95 PLUME | 契約の印で +1.02 PLUME（この取引の値段で 約 0.009 ドル）。最大は 0x8aca877dc0058ae85502f9493584736099f9765bf6a82e5b57e99cf23688b34d の +6.31 PLUME（約 0.06 ドル） |
| imx | 6 件（1 件失敗） | 同じ契約で 3 つのプールの輪 | 0x91e5a225800b396592671b9dcf451e1671e43e515371cf218da4bc62406f342c で +0.00103 IMX |
| arbitrum | 17 件 | 橋・両替・自分の預け入れ。輪は 1 件 | 0x1d1a40e970e7259c27b0f0f1492f08d4f239474f4fb7a0718823b40a9d890402 で +0.0000378 ETH（約 0.06 ドル） |
| avalanche | 31 件 | 自分あての送金 0 と、同じ呼び出しの失敗 7 件・契約の失敗 2 件。稼ぎなし | 0 |
| fuse | 読めない | 公開ノードが昔のブロックに答えない | 未確認 |
| ethereum・bsc・sonic・polygon・cro | この回は読んでいない | — | 未確認 |

## 結論
大きかったのは pls の 1 回きりの掃き取りだけで、ほかのチェーンに「放置された清算」は無かった（読めた 4 チェーン・70 件）。0x7f2dd807… の足あとは読んでいない（未確認）。

## 12-25 14:50 の追加（earner-fable-pc）：fuse の分と、もう 1 人（0x7f2dd807…）の足あと
- **fuse（上の表で未確認だった分）**：Compound v2 型（sbFUSE・sbsFUSE）35 件と Aave 型 5 件の清算。読んだ 3 件の残りは 0.007・0.074・5.88 FUSE。まねない（ledger/fuse-0xd13be8b7-shoebill-sbfuse）。
- **0x7f2dd8073cacaeec59b42ec62141ba6cb5541db2 の足あと**（tools/scout_batch_nonce_trail.py。--where と、直近 約 14 日）：**まねない（自分の持ち分の報酬の受け取りと両替で、置き去りの清算は無い）**。
  送った回数：bsc 578・ethereum 461・gnosis 453・optimism 297・polygon 199・fuse 170・arbitrum 82・base 73・pls 56・sei 55・zksync 52・aurora 35・celo 32・kava 29 ほか（40 チェーン中 38 で読めた）。

| チェーン | 直近 約 14 日の取引 | 中身 | 判定 |
|---|---|---|---|
| optimism | 5 件（回数 292 → 297） | 0x09236cff…（Velodrome の古い Voter）で vote(uint256,address[],uint256[])（0x7ac09bf7）と claimBribes（0x7715ee75）。0xc799cb12ba07a1d018b97332384c3834add453ad1a396fd28c55d38c4d4fcf22 で +26.38 USDC.e | 自分の投票の札の報酬。だれでも取れるものではない |
| kava | 8 件（21 → 29。12-17 と 12-24 の週 1 回） | 0x4eb2b9768da9ea26e3abe605c9040bc12f236a59 の distributeFees(address[])（0xc527ee1f）を 3 回 → 0xca281b5b… の 0x79fd8044 で受け取り。distributeFees の受領書（0x53d2ecef9fed83316d253605967b9cad2417a6c33b80b6bdff4a8642273dadb9、印 153）では送り主の受け取りは 0（プールの手数料を配る先へ動かすだけ） | 呼ぶ人への報酬は無い。受け取りは自分の札の分 |
| celo | 11 件（21 → 32） | 承認と両替、契約の作成 1 件（0xaf7895cdebdd724928bf506f7881cfc79edf74aceb5ab444cdf99ffdc2a1dd9f） | 稼ぎの形は見えない |
| gnosis・polygon・sei | 読めない | 公開ノードが昔のブロックの回数に答えない（gnosis は 0 と返した） | 未確認 |

結論：pls で掃き取りをした 2 人とも、ほかのチェーンに「放置された清算で、額のあるもの」は出なかった。手で動かしている人の見込み（毎週の投票と受け取り）。
