# 偵察役のまとめ 2026-12-24 17:19〜18:05 JST（scout-pc）

## 仕分けた件数
- 流し見の続き 3,905 件（1,775 組・33 チェーン）。サーバーの値での仕分け。深掘り候補 0（ledger/batch-20261224-1720-hits）。24 時間の判定で出た bsc 0x2cd9e2da は受領書で両替と分かった。
- 自動の確かめ（u_earner_verify）：16:30 より後に足された 73 件のうち plausible 44、送り主が台帳に無い 38、そのうち呼び先もノートに無いもの 0。
- 一時借りの名簿 400 件のうちノートに無いのは 1 件（下の 0x8bc95c94）。event_ledger の上位 600 件は全部ノートにある。
- 累計は数え直していない。

## research の単位（0.5）
132 本を見た（結果に取引なし 83 本）。拾った取引 352 件、まだ依頼に無い 18 件の受領書を読んだ：まねる相手 0（ledger/batch-20261224-1724-scout-pc-research）。

## 深掘り（どれも清算以外）
| 相手 | 測った数字 | 判定 |
|---|---|---|
| ethereum Metronome v1 の毎日 0 時（UTC）の移し替え（0x1d917a87・0xf62b10b2・0x5ac17a35 ほか、契約 0x686e5ac5） | 15 日分・毎日 1 回。抜ける額 1 日 約 0.011〜0.0135 ETH の 8〜9 割がブロックの作り手へ。最後の 14 日の手残りは全員で 0.0061 ETH（約 9.5 ドル） | まねない（earners/ethereum-1d917a87） |
| ethereum 0x8bc95c94（Morpho の新しい借り手）と輪の 0x41ca148c | 53 取引。輪の 48 件の残り 0.006168 ETH（約 16.8 時間） | 部品／まねない（同じブロックの取り合い。ledger/ethereum-0x8bc95c94-0x41ca148c） |
| NFT の売り場の差（Seaport 1.6、8 チェーン） | ethereum 9,027 取引ほか、同じ取引で買って売る裁定 0 件 | まねる相手なし（ledger/batch-20261224-1732-nft-and-avantis-scout-pc） |
| 0 時（UTC）の最初のブロックにだけ出る呼び出し（11 チェーン、新しい道具 scout_batch_midnight） | RAIN と Metronome を両方拾えた。新しい相手 0 | まねる相手なし（ledger/batch-20261224-1800-midnight-scout-pc） |
| base Avantis の注文の実行 | 実行 5 件を流し直し、無関係の番地は 5 件とも断り | 取れない（許可制） |

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 495／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、行 18,471、protocols_with_candidates 171。候補の送り主 286 件のうちノートに無いのは 1 件（cap の 0xd2fd4cf9、Pendle の公開ルーターで stcUSD を受け取っただけ。受領書は読んでいない）。
- この回に契約まで読んだ行 3：Metronome V1（ethereum）、Avantis（base）、RealT RMM（gnosis。表では adapter_unreadable。単位 fb_liq_rmm_gnosis がもうある。直近に読めた範囲で清算 15 取引）。
- 清算・CDP 以外の約 30 分類で、番地も名前もノートに無い行は 550（TVL 30 万ドル以上）。ほとんどが adapter_unreadable・no_contract_on_chain・no_module。名前だけ見た。
- Robinhood の LayerBank：Pool 0x433e21dc2bf027910b1635653c2eb630bc7dad43、通貨 8（NVDA・SPY・USDG・WETH・cbBTC・QQQ・SGOV・GLD）。12-05 ごろの 約 40 万ブロックで、チェーン全体の Aave 型の清算は 0 件。借金の額は**未確認**（依頼 1735 は番地の取り違えで読めず、直した依頼 scout-pc-20261224-1758-layerbank-robinhood-4 の答え待ち）。

## coverage の「今回の 3 枠」（wiki 17:00 の版）
- まねできる形の相手：None。盲点の契約：None。
- 見ていない軸：「許可制・取れない」を本物の依頼で確かめたか → Avantis を流し直した。

## 次に作る上位
**無し（ふるいを 3 つとも通った候補は 0 件）。** 次の回の最初に LayerBank の答えを読む。台帳に足すべき署名は無し。

## 未確認・失敗
- 公開 RPC での Robinhood の読みは証明書の確かめに失敗して読めない（回避はしていない）。サーバーへの依頼に回す。
- 輪の 0x41ca148c がブロックの作り手に払った額は見ていない。
- pytest は 17:35 の時点のコードで 3,909 本が通った（終了コード 0、708 秒）。その後に足したのはノート・依頼と、道具 tools/scout_batch_midnight.py（動かして確かめた。専用のテストは無い）。道具を入れた後の全テストは 18:05 の時点で 49% まで失敗なし、最後までは**未確認**。bots は変えていない。
