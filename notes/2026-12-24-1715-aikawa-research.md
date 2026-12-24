# 偵察役のまとめ 2026-12-24 16:26〜17:20 JST（scout-pc）

## 仕分けた件数
- 流し見の続き 1,960 件（1,026 組・27 チェーン。前の終わりは scout-fable-pc の 16:05）。サーバーの値での仕分けで、受領書は読んでいない。深掘り候補 0。
- 自動の確かめ（u_earner_verify）で新しく足された 668 件を判定ごとに分け、plausible 380 のうち台帳に無く呼び先も未見の 26 組から 16 件の受領書を読んだ：まねる相手 0（ledger/batch-20261224-1658-scout-pc-plausible-new）。
- research の取引 32 件・Sonic の輪 87 件の受領書を読んだ。
- 累計は数え直していない。

## research の単位（0.5）
132 本を見た（結果に取引なし 81 本）。拾った取引 366 件。受領書を読んだのは、相手（scout-fable-pc）の依頼に無い 32 件だけ：まねる相手 0（ledger/batch-20261224-1705-scout-pc-research）。

## 深掘り
| 相手 | 測った数字 | 判定 |
|---|---|---|
| ethereum 0xe08d97e1・0x5fdebb59、sonic 0x73a685a0（Flying Tulip の ftUSD の窓口と DEX の輪） | ethereum は 1 件で残り 約 0.0001 ETH（0x33b56d7c…）。sonic は値下がりのころの 15 万ブロックで 66 件・合計 3.42 ドル | まねない（protocols/multi-flying-tulip-ftusd-20261224-1641） |
| Flying Tulip の貸し借りの清算 | 係の取引 4 件は無関係の番地から 4 件とも取り消し | 取れない |
| bsc Green Planet | 値の付く現金は 14 BNBx だけで、その市場の accrueInterest が取り消し | 取れない見込み（protocols/bsc-green-planet） |
| Solidly・Slipstream 型の 65,967 プール | 定価で戻せる持ち分の組 33、計算上の黒字 4 組は全部戻せない | まねる候補 0（ledger/batch-20261224-1656-solidly-erc4626-gap-scout-pc） |

## DefiLlama の調査（3b）
index.json：chains_done_this_round 492／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、行 18,426、protocols_with_candidates 171。この回に契約まで読んだ行は 4（Flying Tulip の ethereum・sonic、bsc の Green Planet、robinhood の LayerBank の途中）。robinhood の Longbow は、調査の表の番地が Morpho Blue と同じ 0x9d53d5e3bd5e8d4cbfa6db1ca238aea02e651010 で、別に読むものは無い。

## coverage の「今回の 3 枠」（wiki 16:06 の版）
- まねできる形の相手：None。盲点の契約：None（表のまま）。
- 見ていない軸：「清算 0 件」のチェーンの市場の中身 → 上の Flying Tulip・Green Planet・Longbow・LayerBank。日付を 12-24 に書き換えた。

## 次に作る上位
**無し（証拠のある候補は 0 件）。** 埋めない。
次の回に最初に読む：Robinhood の LayerBank（DefiLlama で 115.7 万ドル）。0x7ed03a856d52172f9501ab0176f184bad287e546 は本体ではなく Aave v3 型の読み取り用の契約で、ADDRESSES_PROVIDER は 0x6758efc446ee8bde7670b93a6df799dffe8f8969（12-24 17:01 の答えで確かめた）。本体・通貨・12-05 の清算は依頼 scout-pc-20261224-1707-layerbank-robinhood-2 の答え待ち。清算の件数も借金の額も**未確認**。

## 未確認・失敗
- 答えが大きすぎて捨てられた依頼 1 本（1642-longbow、17 MB）。Morpho Blue のような混む契約に 180 万ブロックのログを頼まない。
- 依頼 1650-layerbank のログは中継の切断で 11 本とも読めていない（0 件ではない）。
- 新しい道具：tools/scout_batch_solidlygap.py（動かした）。bots は変えていない。
- pytest は 3,873 本が通った（終了コード 0、800 秒。流し始めた後に直したのは道具 1 本の工場の読み方だけで、その道具は動かして確かめた）。
