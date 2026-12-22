# DefiLlama の名前がノートに無いプロトコルを「競売・決まった時刻の報酬」の目で見る（2026-12-23 04:15 JST、scout-pc）

- 並べ方：全チェーンの調査の表 16,967 行から、名前がノートに一度も出てこない TVL 20 万ドル以上の行（1,194 行）を種類と TVL で並べ、誰でも呼べて報酬か競売がありそうなものを選んだ。

| プロトコル | チェーン・TVL（ドル、読んだ数字） | 調査の理由 | 誰が・何を・いくら（測った数字） | 判定 |
|---|---|---|---|---|
| Reserve Protocol の指数（Folio） | ethereum 3,188 万（Base・BSC は表に TVL が無い） | no_candidate | Base の 12 月の競売 8 回・落札 85 件：0x99b3724f が 4 件で 163.79 ドル、0x35943e19 が 22 件で 55.81 ドル、0x09beccb2 が 5 件で 38.49 ドル。ガスは 1 件 0.003〜0.27 ドル | **取り手あり・作る候補**（earners/2026-12-23-base-reserve-folio-auction） |
| Reserve Protocol の RToken（eUSD・ETH+ の DutchTrade） | ethereum | no_candidate | 未確認（依頼 scout-20261223-0408-reserve-dutchtrade-1・2 の答え待ち） | 保留 |
| Lets Get HAI | optimism 65 万 | no_logs | 値段の更新 7 日 2,352 回 × 0.05 HAI、20 者以上、報酬の 8 割以上がガスに消える。借金の取り出し 6 回 × 1 HAI は 0x21bedc14 が 5 回、期限のその秒 | 取り手あり・まねない／保留（earners/2026-12-23-optimism-hai-keeper-jobs） |
| Reflexer（RAI） | ethereum 148 万 | adapter_unreadable | 報酬の金庫 0x83533fdd の残高が 0 | 取れない（報酬が出ない） |
| SSV Network（時間切れの清算） | ethereum | （表の外） | 30 日で清算 25 件（依頼 0205、216 区間の全部が読めた）。受領書を読んだ 4 件のうち 3 件は持ち主が自分で閉じたもの（2.644・0.0237・0.0327 ETH が持ち主へ）、他人が取ったのは 1 件で 0.386 SSV、ガス 0.000085 ETH（0x53300164b570db7008353ffd4015f8053b03bc019d490ff45aef6c9f4eda684e） | まねない（02:30 の回と同じ相手 0x24e9a54d、最初のブロックで 0.65 ドル。残り 21 件は依頼 scout-20261223-0413-ssv-liquidations で確かめる） |
| Inverse FiRM の DBR の強制補充 | ethereum | （表の外） | 30 日で 0 件（同じ依頼 0205） | 取れない（起きていない） |

- 見ただけで番地が分からず進めなかったもの：MoneyOnChain・RIF on Chain（rootstock 1,216 万・1,111 万、adapter_unreadable）、Open Dollar（arbitrum）。

## 追記（05:27 JST、earner-pc）：SSV の時間切れの清算は、25 件のうち 22 件の持ち主を確かめて閉じる
- 依頼 0413-ssv-liquidations の残高と、公開 RPC（eth_getTransactionByHash）の中身の 1 つ目の引数（持ち主）を突き合わせた。
- **ETH が払い出される形（関数 0xbf0f2fb2）の 19 件は、全部 送り主＝持ち主**（自分の預け金を引き上げただけ。1 件 0.012〜2.64 ETH）。他人が取った ETH は 0。
- 他人が取れたのは SSV で払う古い形（0x8c1d3d03）の 2 件だけで、どちらも 0x24e9a54d が 0.386 SSV。残り 1 件（0xc13ebd31）は持ち主本人。ほかの 2 件（0x42fa8acb・0xe6c457ef）は別の契約を通したもので、出た ETH は 0 と 0.0008。
- まねない（30 日で他人の取り分は 約 1.3 ドル）。
