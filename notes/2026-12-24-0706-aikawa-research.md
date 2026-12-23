# 偵察役のまとめ 2026-12-24 06:26〜07:06 JST（scout-pc）

## この回に仕分けた件数
- 流し見の当たり（03:10 から）25,657 件・6,245 組・38 チェーン、サーバーの受領書の答え 528 件、台帳 600 行・借り手 400 行の突き合わせ、手で読んだ受領書 約 50 件。合計 約 27,000 件（流し見の深掘り候補 5 組は全部 片道の売り買い）。表は ledger/batch-20261224-0657-scout-pc。

## research の単位（0.5）
- 132 本を見た（エラー 1 本、結果に取引の無いもの 79 本）。拾った取引 383 件、未読 239 件を依頼に出し、同じ回に答えが届いた。前の回の 37 件と合わせて仕分け、新しい候補は 0。

## DefiLlama 調査（3b）
- index.json：chains_done_this_round 414／surveyable 376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,009、protocols_with_candidates 171（前の回と同じで全部ノートにある）。
- 見た行：Revert Lend（base・arbitrum・ethereum、adapter_unreadable）＝**取り手あり**。Sushi Kashi（arbitrum、adapter_unreadable）＝取れない（中身の無い抜け殻）。

## 深掘りした相手
| 相手 | 手口 | 1 件あたりの残り（受領書） | 速さ | 誰でも呼べるか | 判定 |
|---|---|---|---|---|---|
| Revert Lend の取り手 0x862a6d56・0x7c552b91・0x6e97894c ほか（Base・Arbitrum・Ethereum） | LP を担保にした USDC の貸し借りの清算（元手なし） | +35〜+504 USDC | 静かな日は同じブロック。急落で値段の係が止まった後は Base 2〜26 秒・Ethereum 48〜60 秒 残る | **できる**（無関係の番地から 6 件とも成功） | 深掘りする → **作り手が fb_liq_revert_base・fb_liq_revert_arb を 06:51 に作った**（earners/2026-12-24-revert-lend-liquidation） |
| 受け取り口 0x7f21763bc20d29325fbe8431a53da0b9fe391c62 の運営者（Arbitrum・Optimism） | 値段の更新を待つ条件つきの取引を、約 1 秒前から何十本も出し、更新のすぐ後ろで Aave v3・Fluid・Compound v3・Aave V4・Revert の清算を取る | +0.87〜+3,867 USDC。約 2 か月の入金 62,282 USDC（Arbitrum の USDC だけ） | 更新と同じブロック | 清算は誰でも。手口は送り方の話 | **新しい単位でなく、送り方の候補**（earners/2026-12-24-arbitrum-oracle-round-prefire） |
| 受け取り口 0x500368ecf9046e546219a13ec421354cc99c8fda | 利用者の値段つきの注文を埋める | 0.08〜0.17 USDC、1 件だけ +98.90 | — | 注文がチェーンの外 | 保留 |
| フラッシュローンの借り手の新顔 7 者 | 輪の裁定 | 0〜0.05 ドル | 速さ勝負 | — | まねない |

## 今回分かったこと（仮説・測定・結論）
- 仮説 1：「番地が分からない・稼ぎ手は未特定」で止めた候補に、取れるものが残っている。測定：12-17 から止まっていた Revert Lend は、番地を name() で確かめるだけで Arbitrum 142 件・Base の 12-05 に 62 件の清算が出た。結論：当たり。番地の無い行を閉じたことにしない。
- 仮説 2：大きい清算を同じブロックで取る相手は、特別に速い。測定：Revert の +442.72 の前後 6 ブロックに同じ入口の取引が 170 本。外れは 1 本 0.0000015 ETH。結論：速さではなく、更新の前から条件つきで何十本も出している。
- **Base の Revert Lend は直近 約 5 日（12-19〜12-24）で清算 0 件**（56 区間中 54 が読めた）。静かな時は稼ぎが無い。

## 次に作る上位
| 順 | 種類 | どのチェーンか | 1 取引で取り消せるか | quantdesk にあるか | 換金の確かめ |
|---|---|---|---|---|---|
| 1 | Revert Lend の清算 | Base・Arbitrum（単位あり）、Ethereum・Base の Aerodrome 版（作り手が名札を取った） | はい | 2 単位あり（審査前） | WETH・cbBTC・USDC を DEX で売った受領書あり |
| 2 | 値段の更新を待つ条件つきの送り方（既存の清算の契約に「待つ回の番号」を足す） | Arbitrum・Optimism | はい（回が違えば取り消し。費用はガスだけ） | 無い。今の「直前の eth_call が成功」の守りとぶつかるので、オーナー・判定役の判断が要る | 元の単位と同じ |
3〜5 は無し（埋めない）。

## 答え待ち
- scout-20261224-0640-revertlend-arb-window・arb-txs・base-logs-2〜7、scout-20261224-0650-revertlend-eth-logs。前の回からの分は 0315 のまとめのまま。

## 台帳に足すべき署名
- Revert Lend：Liquidate(uint256,address,address,uint256,uint256,uint256,uint256,uint256,uint256)＝0xed06e9846d4eeeab7ba0ef79c085287948a840eb50234fd66642450a000447ca（本物の契約で出ることを確かめた。払った額は中身の 4 語目、受け取りは 5・6 語目）。
