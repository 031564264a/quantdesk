# 偵察のまとめ 2026-12-23 09:40 JST（scout-pc）

- 仕分けた件数：流し見の当たり **582,895 件**（44,791 組。前の回から +9,365 件。サーバーの値だけ）。受領書で仕分けた取引は 12-23 の合計 **6,150 件**、うちこの回に新しく届いたのは **447 件**（頼んだのは 1,182 件）。流し見からの新しい稼ぎ手は 0。
- research の単位：**132 本**（取引の無いもの 80）。拾った取引 450 件、うち新しい 175 件を依頼し、届いた分は両側の売買と「増えない」ばかり。
- DefiLlama：chains_done_this_round 264／376、tvl_share_done 1.0、protocols_with_candidates 171。5 件を判定（protocols/llama-20261223-0936-qidao-seamless）。

## 深掘り
| 相手 | 測った数字 | 残っていた長さ | 判定 |
|---|---|---|---|
| **QiDao の清算・Base**（0x45686772・0x0000…a8f851・0xe416749a ほか） | 12-05 の 10 時間に 8 件。元手なしの 7 件で 約 73 ドル（最大 +46.30 USDC）、ガス 約 7 ドル | 751 番は 約 12 分。**ただし当時の売値で計算すると、開いた直後から 1 件目まで −318〜−327 ドルの赤字**。黒字の小口は 4〜60 秒 | 同じ単位の表に足すだけ |
| **QiDao の清算・Optimism**（0x0808f11e） | 22 分で 10 件、ETH が 0.00065 → 0.3046（約 415 ドル、うち 1 件が 0.248）。ガスは 1% 未満 | 大きい 1 件は 30〜40 秒、ほかは 2〜120 秒 | **深掘りする（作る候補 1 位）** |
| Seamless の入れ替えの競売（Ethereum） | 取られた時の倍率 0.99993・1.00039、残りはほぼ 0 | — | まねない（薄い） |
| Optimism 0x94e85e3d の報酬 | 1 件 0.07〜5.47 USDC | — | 取れない（持ち主だけ。NotOwner） |

## 次に作る上位
| 順 | もの | 1 回・1 日の額 | 1 取引で取り消せるか・換金 | quantdesk に |
|---|---|---|---|---|
| 1 | **QiDao の清算**（Optimism を主に、Base・Polygon・Linea・Arbitrum を同じ 1 本で） | ふだんは 0。12-05 は Base 約 73 ドル・Optimism 約 415 ドル（全員の一部）。Base の wstETH の金庫は、ETH が 25〜30% 下がると 41,276 MAI ぶんが割れるが、12-05 の売り場では wstETH 8.5 枚が公平な値段の約 6 割でしか売れず、すぐは赤字になりうる。Optimism は ETH が 19% 下がるまで 0、24% で 163 ドル、31% までで合計 約 640 ドル | できる。Base の MAI は 1 ドルで売り場に USDC 14.7 万。Optimism は USDC 247 しか無いが、買う側なので足りる | 無し |
| 2 | Polygon の gDAI の金庫（QiDao、利息で割れる） | 約 5〜12 ドル × 3 人 | できる。**gDAI を売れるかは未確認**。最初は 01-04〜01-07 ごろ | 無し（1 の表に足すだけ） |
| 3 | Olympus の古い Cooler の没収（前の回。builder が依頼中） | 1 日 2 ドル未満 | できる | 作っている途中 |
4 以降は無し（前の回までの候補は notes/fb/2026-12-23-0840-next の順のまま）。

## 台帳に足す署名（提案）
- LiquidateVault(uint256,address,address,uint256,uint256,uint256)＝0x4d151d3a…（QiDao）。

## 終えられなかったこと
- QiDao の Base の 12 分間は、担保を 3〜4 か所に分けて売れば黒字だったか。自分の契約の形での最後までの試算（Optimism も）。
- Avalanche・Gnosis・BSC の QiDao の金庫の番地（依頼 0928-qidao-crash-* の答え待ち）、gDAI の売り場、Base の読めなかった 157 区間。
- 前の回の残りの ethereum 0x5d1c00b0・0x99e06797。linea 0x738f9ed7・mantle 0x84cd0bd7 が何の契約か。
- 清算の印 42 個を bsc・arbitrum・polygon・plasma・okb・unichain・cro で読むこと（公開ノードが断る）。
- 名前がまだ見ていないもの：Radiant の BountyManager、BendDAO、MetaStreet、GammaSwap、Panoptic、Term Finance、DeltaPrime、Origami。
