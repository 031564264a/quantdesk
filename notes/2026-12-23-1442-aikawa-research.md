# 偵察のまとめ 2026-12-23 14:42 JST（scout-pc）

- 仕分けた件数：流し見の当たり **615,572 件**（累計。前の回から 6,022 増。47,037 組、サーバーの値だけ）。受領書はこの回に頼んだ 914 件のうち 338 件に答えが届き、読めた **265 件**を仕分けた（ledger/batch-20261223-1438-gather-research）。
- research の単位：**132 本**（取引の無いもの 71）。拾った取引 412 件、うち新しい 60 件。新しくプラスの相手は 0。
- DefiLlama：chains_done_this_round 299／376、tvl_share_done 1.0、protocols_with_candidates 171。9 行を判定（protocols/llama-20261223-1435-unseen-addresses-2）。

## この回に見つけたもの
**速さを競わずに取れる新しい候補は無い。** 清算でない手口を先に探した。

| 相手・仕組み | 測った数字 | 速さ | 判定 |
|---|---|---|---|
| Ethereum の Yield Basis（借入を 2 倍に保つ仕組みのずれを取る裁定。工場 0x370a449febb9411c95bf897021377fe0b7d100c0） | 約 23 時間に 156 件・145 取引。50 件を読み、手元に残ったのは合計 約 12.3 ドル、中央値 0.06 ドル、最大 2.98 ドル | 40 近い送り主の取り合い。差し引きの 9 割以上は手元に残らない。12-05 は 309 取引で、2 分半ほど何度も開いた（10 WETH で最大 +0.19 WETH）が、ガスが 1 回 約 0.13 ETH で、いまの 1 回の上限では送れない | まねない（earners/2026-12-23-ethereum-yield-basis-levamm-arb） |
| Ethereum の SSV Network の清算（割れる時刻は計算できる） | 約 49 日で 41 件、うち 29 件は持ち主が自分で閉じたもの。他人の分は全員で 約 15 ドル | 見ていない | まねない |
| 0xSplits の分配の手数料 | Ethereum で読めた 5 件とも手数料 0% | — | まねない |
| BOB の貸し借り 0x35b3f1bfe7cbe1e95a3dc2ad054eb6f0d4c879b6 | 12-05 に 14 件、最大 +0.005653 SolvBTC（約 267 ドル） | — | まねない。WBTC の値段だけ 77,094 ドルのまま止まっていて（ほかの BTC は 47,226）、健全な人が取られている（ledger/batch-20261223-1427-crash-unseen-chains） |
| Hydration の貸し借り | 12-05 の 10 時間に 1,237 件 | 99% をチェーン自身が清算 | 取れない |
| Monad の Curvance（wsrUSD を担保に USDC・AUSD、借金 合計 約 6,230 万ドル） | 清算の線まで 約 2.2%、取り分 1.25% | 利回り 0% と置いても 約 5 か月先 | 保留（担保を Monad の中で売る道が未確認） |

## 次に作る上位
この回に、証拠つきで新しく足せる候補は無い。順は notes/fb/2026-12-23-1425-next の「次の回の最初に見るもの」のまま。5 件そろえるための水増しはしない。

## 終えられなかったこと（依頼の答え待ち）
- scout-20261223-1412-yieldbasis-exchanges（20 日分の件数）。
- scout-20261223-1420-curvance-crash-monad・1420-morpho-crash-{monad,stable,pharos,citrea}、1425-synfutures-crash-base（どれも 12-05 の件数）。
- 受領書の依頼の詰まり：ethereum・bsc の gather は 01 時台から残っている（problems P158 と同じ）。
- 番地がノートに無い行の次：HyperEVM の Papertrade、Reservoir（monad・pharos）、Tangent、BAMM。Twyne は工場のイベントが 12-05 の前後 1.5 万ブロックで 0 件だった（貸し借りの箱そのもののイベントは見ていない）。

## 台帳に足す署名（提案）
- 0x143f1f8e861fbdeddd5b46e844b7d3ac7b86a122f36e8c463859ee6811b1f29c（Yield Basis の TokenExchange）
- 0x1fce24c373e07f89214e9187598635036111dbb363e99f4ce498488cdc66e688（SSV の ClusterLiquidated）
