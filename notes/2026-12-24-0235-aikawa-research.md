# 偵察役のまとめ 2026-12-24 02:04〜02:50 JST（scout-fable-pc）

## この回に仕分けた件数
- 流し見の当たり（直近 3 時間）：**24,049 件**・5,581 組・39 チェーン → 深掘り候補 0 組（前の回の 19,411 件と大半が重なる。新しい分は 約 4,600 件）。
- tx_skim の earners 300 行：送り主の番地がノートに無い行 0。台帳 600 行・借り手 400 行：ノートに無い行 75（harvest 73・清算 2）、借り手 3。
- 依頼の答え scout-20261224-0130-gather-*（23 本）：取引 231 件・139 組。深掘り候補 2 組は訂正済みの相手（arbitrum 0x0f31d983／0x4c1110e0）。
- Compound v2 型の市場の中身：台帳の cToken 129 個 → Comptroller 40 個 → 市場 592 個。この PC で 12 チェーン 319 市場、サーバーの答えで 4 チェーン 14 市場を読んだ（bsc の 263 市場は答え待ち）。
- 手で読んだ受領書 87 件、前のブロックでの流し直し 55 回。
- 合計 約 26,500 件。表は ledger/batch-20261224-0230-fable。12-23 22:15 からの 4 回で約 148,000 件。

## research の単位（0.5）
- 132 本を見た。結果に取引の無いもの 85 本。拾った取引 352 件、未読 44 件を依頼（scout-20261224-0210-fresearch-*）。02:37 に答え 9 本＝取引 40 件・24 組を仕分けた：受領書で増えていたのは scroll 0x8f314cf5 の 2 組だけで、既にノートにある相手（earners/scroll-0x8f314cf5）＝notes/earners に足すものは無し。

## DefiLlama 調査（3b）
- index.json：chains_done_this_round 391／surveyable 376、tvl_share_done 1.0、protocol_rows 17,807、protocols_with_candidates 171（前の回と同じ）。
- 候補つきの行は全員ノートにあるので、貸し借り・CDP で名前も番地もノートに無い行（EVM 62 行）を TVL の順に読んだ：
  - avalanche joe-lend（TVL 1,010 万ドルと出る）＝取れない。12 市場とも現金 0・借金 約 53 万ドル（protocols/avalanche-joe-lend）。
  - zksync reactorfusion＝取れない。借金 約 7.1 万ドル、清算は 30 日で 0 件。
  - bsc unitus（dForce）＝取れない。iUSDT の借金 502 USDT。
  - 残りの行（fuse の Voltage、aurora の Aurigami、pls の Phiat ほか）は番地が分からず未確認（アダプタが読めない行。Web は使わない）。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 速さ・誰でも | 判定 |
|---|---|---|---|---|
| arbitrum 0xe2fff52205d60ef8bcda3a22eae9bdb0d0c46e52（送り主 0xd6ec97b4524e4083cc39f8b058b84c64d876b221） | Morpho・Balancer の無料の借り入れで WETH⇄ARB などの輪 | 28 件・約 1.5 時間で +0.01502 WETH＋1.35 USDC、ガス 0.00161 ETH（約 +21.5 ドル）。0xf73c2d5bbae54995525c573dfb482dc6b74ba6558e245766329b21fc93577336 は +0.0051 WETH | 大きい 3 件は 1 ブロック前だけ通る＝窓 0.25 秒。小さい 3 件は 0.25〜1 秒。契約をだれでも呼べるかは未確認 | まねない（速さ勝負） |
| arbitrum 0x93f92711f7694c0e267f16fe447ee3cb65bf17ed（送り主 0xe9f84051fb895d4d6aaca298c7a54c518fccee4b、受け取り口 0xc30943ab03e3418299fc1b0e7ae00eaf22838f68） | Morpho の無料の借り入れで WETH・USDC・USDT の輪 | 28 件・約 48 分で +0.006845 WETH＋1.08 USDC、ガス 0.000458 ETH（約 +10.7 ドル。うち 0.00524 WETH は 1 件） | 窓 0.25 秒（5 件を流した。利益が無くても取り消さない回があり、通る＝黒字とは言えない） | まねない（速さ勝負） |
| base 0xb787e9c338c55435e6690d20979ab1fa612f1ea5（送り主 3 人） | Morpho の無料の借り入れで WETH→USDT→USDC→WETH の輪 | 28 件で +0.000234 WETH、ガス 0.000188 ETH（約 +0.07 ドル） | ガスの値段を利益まで上げる取り合い | まねない |
| avalanche Joe Lend（Joetroller 0xdc13687554205E5b89Ac783db14bb5bba4A1eDaC） | Compound v2 型の清算（の候補） | 借金 約 53 万ドル、12 市場とも現金 0 | — | 取れない（取った jToken を引き出せない） |
| ethereum CapyFi（Comptroller 0x0b9af1fd73885ad52680a1aeaa7a3f17ac702afa、取り手の契約 0x00acd5005200e7009beb000000e35e1e002b5565） | Compound v2 型の清算 | 借金 約 115 万ドル・現金あり。清算は 約 42 日に 3 件。0xd5ac2a3a737225ce07b44579709273ed69959642ba3f7445fa30a34d9f7e1d07 は返済 14.69 枚で残りほぼ 0（ガス 0.0000259 ETH） | だれでも呼べる。業者の bot が取る | まねない（ledger/ethereum-0x0b9af1fd） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：台帳・流し見・調査の表の「番地がノートに無い」行は尽きたので、残りは「印が出ていない市場」と「印は出るが中身（現金）が空の市場」にある。
- 測定：Compound v2 型を Comptroller の getAllMarkets() から全部並べた（道具 tools/scout_batch_comp2util.py）。ethereum では Fuse の 18 番（fDAI-18 の借金 約 895 万）と Inverse の Anchor が現金なし、sei の 0x71034bf5 は tUSDT0（約 154 万）の現金が 2% 未満。資金のある 8 チェーン 142 市場のうち、現金が借金の 2% 未満なのは Base の Moonwell の 9 市場（mUSDC：借金 607 万 USDC・現金 0.01 USDC、mcbBTC：57.7 cbBTC・17 sat、mWETH：1,275 WETH・ほぼ 0）と zkSync の 0x218ebb63 の 5 市場。印の出ていない Joe Lend は全市場が空。
- 結論：TVL や借金の大きさより先に「担保の市場の現金」を読む。Base の Moonwell は借金 約 1,458 万ドルのうち 約 1,350 万ドルが現金の無い市場にあり、うちの単位の「cash_short」の負けはこの形（既に fb/2026-12-23-2312 で調べ済み＝だれかの預け入れの 1〜2 ブロック後に取られる速さ勝負）。新しく作れる相手は出なかった。

## 次に作る上位（この回の分）
| 順 | 種類 | 資金のあるチェーンで作れるか | 1 取引で取り消せるか | quantdesk にあるか | 換金の確かめ |
|---|---|---|---|---|---|
| 1 | Arbitrum の WETH⇄ARB・WETH／USDC／USDT の輪（0xe2fff522・0x93f92711 と同じ。証拠 0xf73c2d5bbae54995525c573dfb482dc6b74ba6558e245766329b21fc93577336・0x9776b4df273d17c322485835f68c53dbabcb78257fda0944c1679ecd1c8a839d） | Arbitrum で作れる | はい（無料の借り入れ。利益が無ければ取り消し） | 輪の単位あり（atomic_arb_arb1、負け続き） | WETH・USDC で受け取る。窓 0.25 秒が主なので、今の速さ（0.46〜2 秒）では取れない＝順位は形だけ |
| 2 | Arbitrum の輪のうち 0.5〜1 秒残る小さい回（0x5492e6d75be7009aa9272e4376af3199a586b60b8bbbd39d11349baabb899da5：4 ブロック残り・+0.0000946 WETH・ガス 0.0000178 ETH） | Arbitrum | はい | 同上 | WETH。1 回 約 0.1 ドル。6 件中 3 件がこの形（標本が小さい） |
| 3 | Base の Moonwell で現金が戻った直後の清算（mUSDC・mcbBTC・mWETH の担保） | Base | はい | fb_liq_moonwell_base・split_base（cash_short で負け） | 受け取りは借入の資産。現金が戻って 1〜2 ブロックで取られる＝速さ勝負（既知） |
この回も「まねできて、残りがガスを超える」新しい相手は見つからなかった。

## 答え待ち
- scout-20261224-0230-comp2util-*（17 チェーンのうち 13 本。bsc の 263 市場はこの依頼だけ）。
- 前の回から：scout-20261223-2222／2224-newmkt-*（74 本。02:35 の時点で答え 0 本）、scout-20261224-0137-monad-euler-*、scout-20261223-2240-fsigs-* の bsc・arbitrum。

## 台帳に足すべき署名
- 新しい印は無し。台帳は清算の印が出た cToken だけを載せるので、同じ Comptroller のほかの市場と「現金」を載せる列（getAllMarkets・getCash）があると、畳まれた市場を機械で外せる。
