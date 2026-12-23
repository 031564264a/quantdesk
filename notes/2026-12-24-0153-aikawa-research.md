# 偵察役のまとめ 2026-12-24 01:23〜01:55 JST（scout-fable-pc）

## この回に仕分けた件数
- 流し見の当たり（直近 2.5 時間）：**19,411 件**・4,915 組・39 チェーン → 深掘り候補 2 組（どちらも base 0x30163b4f＝在庫の売り買い）。
- 調査の表（llama_survey）：**38,812 行**（親と子を別に数えた）。候補つき 351 行、送り主の番地がノートに無いもの 0。
- research の単位：132 本（取引なし 78 本）・取引 373 件。未読 240 件を依頼し、01:52 に答え 17 本＝209 件・130 組を仕分けた（プラスの輪 3 組は既にノートにある相手で、1 回 0.004 ドル以下か CoW の solver）。
- 台帳 600 行・借り手 400 行：未見 78 行（harvest 74・清算 4）・借り手 1。
- 依頼の答え scout-20261223-2240-fsigs-*（8 本）：ログ 2 本（monad の Euler）。bsc は 32 区間とも読めていない。
- 手で読んだ受領書 約 45 件、ログ 約 280 本、昔のブロックの eth_call 約 70 回。
- 合計 約 59,000 件。累計は前の回までの約 38,800＋23,700 に足して、12-23 22:15 からの 3 回で約 121,500 件。表は ledger/batch-20261224-0150-fable。

## research の単位（0.5）
- 132 本を見た。結果に取引の無いもの 78 本。拾った候補（取引）373 件、うち未読 240 件。受領書で差し引きがプラスだった輪は 3 組（ethereum 0x4c521367→CoW、optimism 0x88d458ad、optimism 0x0afd3125）。どれも既出で小さい＝notes/earners に足すものは無し。

## DefiLlama 調査（3b）
- index.json：chains_done_this_round 384／surveyable 376、tvl_share_done 1.0、protocol_rows 17,785、protocols_with_candidates 171。
- 候補つきの行は全員ノートにあるので、この回は「単位の無いチェーンの貸し借り」を TVL の順に 6 行読んだ（protocols/llama-20261224-0150-no-unit-chains-fable）：monad の Euler V2＝取り手あり・保留、tempo の Morpho Blue と Midnight＝取れない（借り手がほぼ居ない）、citrea の Morpho・Mystic＝静かな日は 0 件、megaeth＝未確認、ink の Tydro＝既にある。
- 候補の無い行の理由：adapter_unreadable 8,605、no_module 7,616、no_logs 7,501、理由なし 4,907、no_contract_on_chain 2,346、chain_unreachable 1,822、not_evm 1,795、no_address 1,143。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 速さ・誰でも | 判定 |
|---|---|---|---|---|
| base 0x5cc4d28f9e4f2c4fe22cea91e3ff4b3f3d6d146a（受け取り口 0xd3b81be142fdbf8118b644ad15c4ff8ea7c64c76） | Morpho の無料の借り入れで WETH・USDC・USDT の輪 | 2.2 時間に 275 回。20 件で +2.83 USDC、ガス 約 1.12 ドル（0xee16acec77c7370c06fbf4d87223c3704fd32e470eaa4424109fcc9833fa9154 ほか） | 契約はだれでも呼べるが利益は受け取り口へ。窓 0.2 秒以下（7 件を前のブロックで流した） | まねない（速さ勝負） |
| base 0x30163b4fed5f6dfddcbb8b26d20326bb858775f8（送り主 4 人） | 自分の在庫で WETH を買い、約 92 分後に売る | 14 件とも片道の両替（0xe3b49e89541e12771a96cfabc5ef152a0bbdbea4182b440cdf6030bcac9fb2ba）。流し見の +59.66 ドルは手取りではない | 自分の資金・値動きの危険 | まねない |
| monad の Euler V2（工場 0xba4dd672062de8feedb665dd4410658864483f1e、取り手 0xdc3e7a8663d0f94b9f27d4c04d40063553a3fa65 ほか） | 担保を売って返す清算 | 金庫 178・借金 約 1,670 万ドル。12-05 に 2 件：返済 8,200 USDC で残り 404.8 WMON（約 2.8 ドル、0x23fd8b74f8568a40c9e5ce8d8a2e2aa5aacd630c755cd2041b947458970848a6）。直近 約 14 時間は 0 件 | だれでも呼べる。窓 0.3〜0.7 秒 | 保留（Monad は本番の表に無い。protocols/monad-euler-v2） |
| ethereum の Beefy の harvest（0x7e79a8173b3f63395d6a59f8ca4af214c29d359b → 0x1fd3a401466c39dc1376ceb9b76397841be2dfa6） | まとめて harvest して呼び出しの報酬をもらう | +0.000361955 WETH、ガス 0.000357752 ETH（0xf224780d2b1038d967e88d94b86766e77b5b04b047e19acff34495e16ca63ac9） | だれでも呼べる。報酬＝ガス | まねない（前のノートのとおり） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：流し見・台帳・調査の表の「番地がノートに無い」行はほぼ尽きた。残りは、チェーンごと単位が 1 本も無い所にある。
- 測定：チェーンごとに貸し借りの TVL と単位の数を並べた（387 チェーン）。単位 0 で貸し借りが大きい EVM は monad（6.5 億ドル）・stable・plasma・pharos・tempo・citrea・megaeth。Tempo の Morpho は TVL 5,690 万ドルと出るが、借金のある市場は 1 つ（9,087 ドル）だけ。Monad の Euler は借金 約 1,670 万ドルで、9 割が利回りつきのドルを担保にした借り。
- 結論：TVL の大きさは借り手の数を表さない。工場の一覧（Euler の getProxyListSlice）や 1 日分のイベントで「借金のある市場」を先に数える。値動きで割れる大きい市場は Monad の eUSDC-12（FXRP 担保・126 万 USDC）だけだった。

## 次に作る上位（この回の分。上の 3 つまでが証拠つき）
| 順 | 種類 | 資金のあるチェーンで作れるか | 1 取引で取り消せるか | quantdesk にあるか | 換金の確かめ |
|---|---|---|---|---|---|
| 1 | Monad の Euler V2 の清算（FXRP 担保の eUSDC-12 0x1905eddf5943ef6c92ccf1469bd40fc2cb4a77b0 と shMON 担保の eUSDC-7） | Monad は live/limits.yaml に無い（paper だけ） | はい（担保を売って返す。相手の 0x23fd8b74… と同じ形） | 型は fb_liq_euler_arb_0a1e・base_c64f。Monad の単位は 0 本 | 12-05 に 118 万 WMON を 1 取引で 8,200 USDC に売れている。FXRP の売り場は未確認。eUSDC-12 は担保 263 万ドル × 68% ÷ 借金 126 万ドル＝1.42 で、FXRP が −30% まで割れない（01:54 追記） |
| 2 | Base の WETH／USDC／USDT の輪（0x5cc4d28f と同じ） | Base で作れる | はい | 輪の単位はあり（負け続き） | USDC で受け取る。窓 0.2 秒以下なので順位は低い |
| 3 | Ethereum の Beefy の harvest のまとめ呼び | Ethereum（ガスの上限 2 gwei） | はい | 止めた keeper の単位あり | WETH で受け取る。報酬＝ガスで残らない |
この回は「まねできて、残りがガスを超える」新しい相手は見つからなかった。

## 答え待ち
- scout-20261224-0137-monad-euler-liq-d1205・-last-0・-last-1（Monad の Euler の清算の印。読めなかった区間の分）。
- 前の回から：scout-20261223-2240-fsigs-* の bsc（32 区間とも読めず）・arbitrum、scout-20261223-2215-fgather-ethereum・-bsc、newmkt（74 本）。

## 台帳に足すべき署名
- Euler V2 の Liquidate(address,address,address,uint256,uint256)＝0x8246cc71ab01533b5bebc672a636df812f10637ad720797319d5741d5ebb3962 は台帳に euler_v2 としてあるが、monad の行が 0 件（調査の表が rpc_error）。monad の工場 0xba4dd672… の金庫を台帳の対象に足す。
