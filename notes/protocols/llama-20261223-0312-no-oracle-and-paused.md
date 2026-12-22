# DefiLlama の候補なし 8 プロトコルを「値段の読み取りを使わない・止まっている」の目で見る（2026-12-23 03:12 JST、scout-pc）

- 候補 572 件は全部ノートにある。名前がノートに一度も出てこない貸し借り・CDP・デリバティブ（TVL 25 万ドル以上）を全チェーンの表から並べ、そこから選んだ。

| プロトコル | チェーン・TVL（ドル、読んだ数字） | 調査の理由 | 誰が・何を・いくら（測った数字） | 判定 |
|---|---|---|---|---|
| Sovryn | rootstock 1,440 万 | rpc_error | 止まる前は 11 番地が期限の延長を呼び、1 件 0.0003 RBTC（残り 約 0.00023）、全員で 1 日 約 63 ドル。いまは止まっていて期限切れ 178 件 | 取り手あり・見張る候補（earners/2026-12-23-rootstock-sovryn-rollover） |
| Frankencoin | ethereum 4,880 万 | no_candidate | 0x2ff82bd2 が競売で 1 件 0.0089 ETH、残り 0 ブロック | 取り手あり・まねない（earners/2026-12-23-ethereum-frankencoin-challenge-auction） |
| Cooler Loans（MonoCooler 0xdb591ea2） | ethereum 1.59 億 | no_candidate | 依頼 0029 の答え：読めた範囲で清算 0 件。借り手 39 人（借金の 71% 分）の最大の割合 3,125.47、清算の線 3,154.42。利息は年 約 0.5% なので、いちばん近い人でも 約 1.8 年先 | 取れない（待っても割れない。線が変わるときだけ） |
| fx Protocol | ethereum 2,681 万 | no_candidate | PoolManager 0x250893ca の harvest は、無関係の番地から 2 プールとも 0xe2517d3f（権限なし） | 取れない（許可制） |
| Monolith Market・Swan DAO | ethereum 930 万・886 万 | no_logs・adapter_unreadable | 7 市場を全部読んだ。誰でも償還できる借金は SwanUSD 2,517・invUSD 1,126 だけで、償還の手数料が 1.75%・2.5% | 取れない（小さい） |
| Rocket Pool（RPL の競売） | ethereum | （表の外で確かめた） | 競売の数 0、始める設定が 0 | 取れない（始まっていない） |
| Superfluid（残り 8 チェーン） | — | no_logs | 依頼 0218：清算は gnosis の 2 件だけ、ほかは 0 件（avalanche・bsc は半分、celo・optimism・polygon は 2〜3 割の区間が読めず） | まねない（前の回と同じ） |

- 結論：時間で始まる仕事は、許可制・小さい・最初のブロックの競争のどれか。例外は「止まっているもの」で、止めが解ける時刻は誰にも前から分からず、見張る費用は 1 日数回の eth_call だけ。
