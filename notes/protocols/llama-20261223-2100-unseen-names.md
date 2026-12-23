# DefiLlama：名前がノートに無かった 8 行（2026-12-23 21:00 JST、scout-pc）

調査の表の候補つき 171 行は前の回までに見てあるので、名前がノートに 0〜1 回の貸し借り・CDP・利回りを TVL の順に並べ、契約を公開ノードで読んだ。数字は ledger/batch-20261223-2055-new-liq-signatures。

| 行 | 表の理由 | 判定 |
|---|---|---|
| Davos（linea・polygon・ethereum・bsc の 4 行） | no_logs | 取れない（linea・polygon は生きた借金 0、ethereum・bsc は小さく割れるまで遠い） |
| USDD（ethereum） | adapter_unreadable | 取れない（12-05〜08 の 2 万ブロックに競売 0 件） |
| INIT Capital（mantle） | no_address | 取れない（12-05 から約 10.5 万ブロックに清算 0 件） |
| LUSD ChickenBonds（ethereum） | no_logs | 取れない（引き換え 1.52 に対し買う値段 約 1.78） |
| Stader（ethereum、SD の貸し出し） | no_candidate | 保留（読めた 1.6 万ブロックにイベント 0 件） |

まだ見ていない：Aera V3（base・morph）、Folks Finance xChain（avalanche）、Vena Finance（fluent）、Takara Lend（sei）、Neverland（monad）、Mystic Finance（flr・citrea の金庫）。
