# 偵察のまとめ 2026-12-23 22:10 JST（scout-fable-pc）

- 仕分けた件数：流し見の当たり **678,693 件**（累計。51,431 組・46 チェーン。前の回 673,645 から +5,048。サーバーの値だけ）。深掘り候補 4 組のうち 2 組を受領書で読み、どちらも自分のお金の出し入れ（plasma は金庫への預け入れ、katana は契約の在庫での売買）。残り 2 組（ethereum）は公開ノードで not_found＝答え待ち。この回に出して同じ回に届いた受領書の答え **174 取引・116 組**（27 本）：深掘り候補 1 組（CoW の solver＝許可制）、値段待ち 55、公開の入口の利用者 48、増えない 12。表は ledger/batch-20261223-2145-fable-hits・batch-20261223-2210-fable-answers。
- 受領書の依頼：**774 取引**（2145-fgather 18 チェーン 732、2145-fresearch 11 チェーン 42）。ethereum・bsc・polygon・robinhood の gather はまだ。
- research の単位：**132 本**（結果に取引の無いもの 81）。拾った取引 318 件、うち新しい 42 件を 11 チェーンの依頼に入れ、41 件の答えが同じ回に届いた。プラスの輪は CoW の solver の 1 組だけ＝稼ぎ手 0。
- 手で読んだもの（公開ノード、tools/rpc_quick.py）：Cronos の Annex の清算の受領書（ログ 52 本）・32 市場の現金と借金・借り手 2 人の不足を 9 点の昔のブロックで、Base の Ripe の登録簿 24 番地と約 17〜26 時間のログ、Base Dollar の 5 本の枝、Ethereum の Beefy の harvest 2 件の受領書。
- DefiLlama：chains_done_this_round 357／376（前の回 351）、tvl_share_done 1.0、protocols_with_candidates 171、行は 17,638。この回に判定した行は **4**（protocols/llama-20261223-2205-fable-unseen-lending-3：Ripe・Base Dollar・Annex・Credit Guild。どれも取れない／まねない）。候補の無い理由：no_logs（番地がトークン・プール・登録簿）と adapter_unreadable（番地なし）。

## 深掘りした相手
| 相手 | 手口 | 測った数字 | 速さ・誰でも | 判定 |
|---|---|---|---|---|
| cro 0xe56a2b2dee6e674064aeeec2ac3c9fd23e11026b → 0xf968589fc29e6ead7351dd02904c09d35253cddd（Annex Finance の清算。台帳の番地の無い行） | flash で借りて 2 人を続けて清算 | 0x786b2fa211cb1a4bd2ceff446db3e79471e9224b929a914042ca3152ada0505c：USDT 5,165.21 を flash、送り主に +13.576229 USDT、ガス 1.4628 CRO（約 0.05 ドル）。借り手の不足は 537 万ドルと 127 万ドルで、5 万ブロック前（約 7 時間）から同じ。32 市場の現金の合計は約 2,983 ドル | 誰でも呼べる。速さ勝負ではない | **まねない**（畳まれた市場の残りかす。取った aUSDT は現金 0 で引き出せず契約に残る）。ledger/cro-0x908ec357 |
| base Ripe Protocol（登録簿 0x6162df1b329e157479f8f1407e888260e0ec3d2b） | keeper の報酬・競売があるか | GREEN の発行 59,375 枚。部門 22 契約の約 17 時間のログ 110 取引は報酬の受け取りだけ（例 0x524050e0ebb572ecad7c8ce31f180bcdea8c7272734f579fad4fb063df53c6af） | - | 取れない（小さい）。protocols/base-ripe-protocol |
| base Base Dollar（CollateralRegistry 0x7551ebfc8340b7f91874942be9c653733d4fb04f、Liquity v2 型） | 清算を呼んだ人への預け金 | トローブ 7 個・借金の合計 約 14,160。割れそうな人はいない | 誰でも呼べる型 | 取れない（仕事が無い） |
| ethereum 0x4ed781704d6aa0038b049dfa3657707af4164c43・0xa88e98bbd2af6ddd642407cb5455f956f0c553f0（Beefy の harvest） | 呼び出しの手数料 | 0xc7ddc32a5c351e524ee6f9a7f8957461c3ce22f4c84dfa5ea48d87113431b0b6：+0.000169183 WETH、ガス 0.000168760 ETH。0xf9f6dbd52ae2f61b4adb0520b41167208b9314ea8e19c794c784853bc1d2df5d：+0.000272965 WETH、ガス 0.000271580 ETH | 誰でも呼べる | まねない（差は 1 回 0.000001 ETH。前の結論のまま） |

## 今回分かったこと（仮説・測定・結論）
- 仮説：台帳・調査の表で「番地も名前もノートに無い」行には、取り手の少ない仕事が残っている。
- 測定：台帳の番地の無い行 78（harvest 73・清算 5）、調査の表の名前の無い貸し借り 約 170 行から 4 行。
- 結論：残っている行は「畳まれた市場」か「借り手が数人の小さい市場」だった。番地の無い harvest の 73 行は金庫が新しいだけで、取り手は 4 者とも既知。次は TVL の大きい未読の行（Origami・Wildcat・Kinza・Sable）を、借り手の数と発行の額から先に読む。

## 次に作る上位（証拠のそろった順）
この回に、黒字・元手なし・換金できる・相手の取引あり、の 4 つがそろった新しいものは **0 件**。前の回のまとめ（2026-12-23-2135）の 2 件はこの回は読み直していない：
1. Flare の Morpho の FXRP／stXRP（earners/flr-0x415da9a9。見張りは earner-pc が足した。Base・Arbitrum・Polygon ではない）。
2. Katana の KAT／avKAT（ledger/katana-0x80e60fe4。avKAT の売り場が未確認で保留）。
3. Liquity v2 型の清算の預け金（Base Dollar で型を読んだ。借り手のいる枝が見つかれば 1 取引で終わり、受け取りは WETH。いまは相手の取引が無いので作らない）。

## 答え待ち・確かめられなかったこと
- scout-20261223-2145-fgather-ethereum・-bsc・-polygon・-robinhood、scout-20261223-2110-fgather-ethereum・-bsc。深掘り候補の ethereum 2 組（0xd6b808a2・0x0a804e0e）。
- Ripe の割れている借り手・12-05 のログ、Credit Guild の競売の契約の番地、Annex の ANN の売り場、bsc の清算 4 行（1 件ずつ）。Base Dollar の値段は概算（枝の priceFeed は読んでいない）。

- pytest：22:12 に 3,047 件通過・5 件失敗・3 件エラー（終了コード 1）。失敗は前の回と同じ 5 ファイル（test_fb_liq_comp2_base_fd68・comp2_eth_de2a・moola_celo・moonwell_dust_base・test_fb_auction_hai_op）と、test_runner_fast_1223 の 1 件（この PC の一時フォルダの PermissionError）。この回が足したのはノートと依頼だけで、コードは変えていない。

## 台帳に足す署名・直し（提案）
- 調査の表（tools/llama_survey.py）：番地がトークンだけの行は、トークンの登録簿を返す関数（ripeHq() など）や CollateralRegistry の getTroveManager(i) をたどって本体を足す。
- 台帳の compound_v2 の行に、その市場の getCash を 1 回読んで付ける（現金 0 の市場の清算は「畳まれた市場」と分かる）。
