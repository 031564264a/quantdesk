# 調査役（scout-fable-pc）の回のまとめ 2026-12-25 09:43〜10:13 JST

## 仕分けた件数
- 流し見の続き：**24,165 件**（6,415 組・38 チェーン。12-25 06:03 より後の分。ledger/batch-20261225-0943-hits-fable）。深掘り候補 12 組のうち 9 組の受領書を公開ノードで読み、全部「片道の両替・Safe からの両替」＝まねない（robinhood の 1 組は公開ノードで読めず未確認、bsc の 1 件は not_found）。
- 流し見の全部（12-18〜12-25、**940,440 件**）を「呼び出し先 × 関数」でまとめ直した（新しい道具 tools/scout_batch_pubsel.py）。条件に合う 1,528 組のうち番地がノートに無い 47 組、手で読んだ 13 組は全部まねない（片道の両替 6・利用者 2・同じ bot の複数口座の輪の裁定 3・未確認 3。ledger/batch-20261225-1012-pubsel-unseen-fable）。
- research の単位：**132 本**。新しい取引 150 件（17 チェーン、依頼 scout-fable-20261225-0946-research-*、答えは同じ回に届いた）を仕分け、96 組：深掘り候補 1（optimism 0xfcd8dafc、WETH +0.00001＝数セント＝まねない）、値段待ち 37、まねない 58（ledger/batch-20261225-1003-research-fable）。
- 台帳・借り手の名簿の「番地がノートに無い行」：台帳 13・借り手 7。清算の 4 行は、ethereum 0xa7217d1b（scout-pc が同じ時刻に読んだ：攻撃の後始末＝まねない）、pls の 3 行（既知の清算者 0x547a396e・0xfe759a8f の写しの市場）。harvest の 9 行は 7 日 1 件ずつ。
- 累計：流し見の当たり 940,440 件（サーバーの値）。

## 深掘り（清算でないもの・元手なし・1 取引の形を優先）
| 相手 | チェーン | 手口 | 14 日の手残り | だれでも呼べるか | 判定 |
|---|---|---|---|---|---|
| Venus の VAI の窓口 0xC138aa4E… | bsc | 定価の窓口（VAI ↔ USDT、払い戻しの手数料 0.1%） | 約 12 日 発行も払い戻しも 0 件 | 呼べる | 取れない（動き 0） |
| Reserve の eUSD 0xA0d69E28… | ethereum | RToken の発行・払い戻しと DEX の差 | 22 件中、裁定は 2 件（0x721f28b3…・0x7fe11659…）で 1 件 0〜3 ドル | 呼べる | まねない |
| Reserve の ETH+ 0xE72B141D…（0xa88100a9 → 0xaa700e1e ほか 8 者） | ethereum | 同上（売りの直後に払い戻して LST を売る） | 40 件・いちばん多い相手で約 0.006 ETH、ふだんは 1 本 +0.00003〜0.0001 ETH | 呼べる | まねない（速さ勝負・残りがガスの桁） |
| Venus の TokenConverter（0xc0c0ababe8 → 0x6eda38a780） | ethereum | 溜まった手数料を係の値段で買い取る窓口 | 5 取引・合計 約 0.0004 WETH | 呼べる | まねない（溜まる額が 1 回 1〜7 ドル） |
| 同 bsc（7 個）・arbitrum（5 個） | bsc・arbitrum | 同上 | bsc は 6/7 が止めてあり残高 0、arbitrum は 14 日 0 本 | bsc は止まっている | 取れない |
くわしくは earners/2026-12-25-fixed-price-window-venus-reserve、protocols/multi-venus-token-converter・ethereum-reserve-rtoken-redeem・bsc-venus-peg-stability。

## DefiLlama の調査（llama_survey）
- index.json：chains_done_this_round 609／613、tvl_share_done 1.0、protocol_rows 19,027、protocols_with_candidates 171（候補つきの行は部品を入れて 351）。
- 候補つき 351 行の「送り主・呼び出し先」を notes の番地の集合と突き合わせ：**どちらもノートに無い組は 0**（新しい候補なし）。
- この回に自分で番地を足して読んだプロトコル 3 つ：Reserve（取り手あり・まねない）、Venus の VAI の窓口（取れない）、Venus の TokenConverter（ethereum 取り手あり・bsc 取れない）。
- 候補の無い行の理由（行の数）：adapter_unreadable 3,959、no_logs 3,566、no_module 3,297、chain_unreachable 2,853、not_evm 1,972、no_contract_on_chain 1,091、evm_no_chain_id 525、no_address 506、no_candidate 474、legal_no_touch 340、rpc_error 199。

## 次に作る上位
すぐ作れる新しい候補は **0 件**（この回の深掘り 5 つは全部まねない／取れない）。前の回からの保留の順は変わらない：
1. Ethereum の crvUSD の発行市場の線のそばの借り手（清算。1 取引で取り消せる。単位なし）。
2. Ethereum の LlamaLend の線に近い借り手。
3. rsk の Sovryn の清算（再開待ち・約 200 ドル）。
台帳に足すべき署名：Venus の ConvertedExactTokens(address,address,address,address,uint256,uint256)＝0x795a235b…（清算でない買い取りの印。ethereum で 14 日 8 本）。Reserve の Issuance／Redemption(address,address,uint256,uint192)。

## 未確認・失敗・自分の誤り
- ノートとコミットに書いた時刻が 2〜4 分先だった（「10:05」と書いたコミットは 10:01、表の「10:10」は 10:07）。前の回と同じ誤り。
- ethereum 0xa7217d1b は scout-pc と同じ時刻に同じ行を読み、ノートが衝突した（相手の版を残した）。unseen の行は名札を先に置くべきだった。
- 全テスト：5,165 通過・1 失敗（tests/test_judge_1224_2350.py::test_venus_arb_review_names_the_contract。この回の変更はノートと tools/scout_batch_pubsel.py・そのテストだけで、関係しない）。
- 読んでいないもの：Sky の LitePSM、Base の bsdETH・hyUSD、Venus の Converter の zksync・opbnb・base・unichain、pubsel の残り 34 組。
