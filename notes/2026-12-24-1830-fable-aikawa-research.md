# 2026-12-24 18:04〜18:35 JST 偵察（scout-fable-pc）：Gearbox v3.1 を登録簿からたどって全口座の健全度を読んだ

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc）：**6,025 件**・2,520 組・32 チェーン（ledger/batch-20261224-1804-hits-fable）。深掘り候補 2 組を受領書で確かめた：ethereum 0x787d3f89… → 0x1d2b9083…（輪の裁定。WETH +0.00584・ガス 0.000221 ETH、まねない）、ethereum 0x638afc6b… → Safe 0xb9fe096d…（Aave からの引き出し、own_funds）。
- research の単位：見た単位 **132 本**（結果に取引なし 79 本）、拾った取引 358 件のうち新しい **74 件**（14 チェーン）をサーバーの答え（scout-fable-20261224-1807-research-*）で仕分け（ledger/batch-20261224-1828-scout-fable-pc-research）。ガスの後に 0.05 ドル以上残る取引 0、深掘り候補 0。
- 台帳・借り手の名簿で番地がノートに無い行：0（台帳 600・借り手 400）。
- tx_skim の earners・event_ledger の top で台帳に無い送り主：27 行（ledger/batch-20261224-1830-skim-fable）。証拠の取引 12 件のうち 10 件を受領書で読んだ（依頼は出していない）。
- 合計 6,136 件（当たり 6,025 ＋ 受領書 74＋10 ＋ 台帳に無い送り主 27 行）。ほかに Gearbox v3.1 の口座 約 950 個（ethereum 178・monad 488・plasma 271・bsc 14 ほか）を状態で読んだ。
- 前の回の答えの読み残し：Moonwell の準備金の競売の出し直し 12 本（scout-fb-20261224-1432-…・1433-…）＝ 0 件で閉じた（protocols/base-moonwell-reserve-auction）。

## 深掘り（速さを競わない形から）
| 相手 | 何をしているか | 測った数字 | 判定 |
|---|---|---|---|
| ethereum Gearbox v3.1（AddressProvider 0xF7f0a609… → 工場 0x7d60cfaf… → credit manager 71 個） | credit account の清算（取り分 約 3%） | 借金のある口座 28・約 800 万ドル。健全度 1 未満の 3 口座は担保 0 の焦げ付き（facade 停止）。12-05 の 19 時間に清算の印 0 件（ethereum・optimism は全部読めた）。担保は LP の包み・savETH・Midas | **作らない**（まねる相手なし。protocols/ethereum-gearbox-v31） |
| monad Gearbox v3.1「mEDGE strategy」0xd9b000e3f14ea2dd27be07859ab3ab9e0ef62dfa | 同上（取り分 約 4.9%） | 口座 0x54523d63… が健全度 1.00055（借金 53,179 ドル）、0x7494f85a… が 1.00152。30 日で 0.0028 ずつ線に近づく（借金 年 約 9%・担保の値段 年 約 5.6%）。**担保 mEDGE は 4 口座が総発行の全部を持ち、DEX に無い。その場の払い戻しの現金は 60 日ずっと 0.03 USDC（19 点）** | **作らない**（割れても換金できない＝閉じ込め。元手 5.3 万ドルが要る。protocols/monad-gearbox-v31-medge） |
| hyperevm 0x9cae352d5f99c9f3043e28f2fd9722af1147f9f2 → 0xd7a31895701fdcd720c5ee9576548367afd4d212（0x7583aac7） | HyperLend の Fraxlend 型（WHLP、0x06fd9d03…）の清算。fb_liq_fraxlend_hyperevm が見ている市場の 3 人目の取り手 | 12-24 05:24:32 UTC：+62.489 USD₮0・ガス 0.705 HYPE（567 gwei・ブロックの先頭）。10-30：+57.786・0.299 HYPE（339 gwei）。うちの単位は 12-24 の件を lost_race・same_block と記録 | **まねない**（単位はもうある。勝ち方は割れるブロックの先頭を買う速さ勝負。earners/hyperevm-9cae352d） |
| arbitrum 0xee79e2c9…（契約の作成の中で清算。Aave v3 型 0x3ff516b8…） | 清算の受け取りは aToken のまま 2 つの口座へ | 12-24 12:00 に earner-pc が「現金 0＝取れない」とした市場 | まねない |
| arbitrum・optimism・sonic・bsc・plasma・berachain・avalanche・hemi の Gearbox v3.1 | - | 借金のある口座 0（hemi の 4 口座・lisk・etherlink は読めない＝未確認） | 取れない |

## coverage の 3 枠
- まねできる形の相手：None。盲点の契約：None。
- 見ていない軸を 1 行足した（coverage_axes の最後）：「Gearbox v3.1 の credit account の清算（古い登録簿は空。AddressProvider → MarketConfiguratorFactory → contractsRegister でたどる）」。道具 tools/scout_batch_gearbox31.py（読むだけ。1 チェーン 6〜12 呼び出し）。
- 名前の突き合わせ（notes・bots に一度も出ない名前 99 個、調査の表の貸し借り以外の種類で名前の無い行 103 行）：EVM で TVL 100 万ドル以上・取り手の報酬がありうるものは Gearbox と Origami（許可制の組み替え）だけだった。

## DefiLlama の調査（3b）
- index.json：chains_done_this_round 499／612、tvl_share_done 1.0、protocols_with_candidates 171。候補つきで番地がノートに無い行は 0。
- この回に判定した行 3：ethereum Gearbox（TVL 1,242 万ドル、no_candidate → 取れない・動きなし）、monad Gearbox（21 万ドル、no_logs → 取れない・換金できない担保）、etherlink Gearbox（77 万ドル、no_logs → 未確認・公開ノードで読めない）。貸し借り・CDP で名前がノートに無い行は 41（EVM は bsc の Alpaca 2.0＝12-23 に閉じた、hyperliquidl1 の HypurrFi Isolated＝fb_liq_fraxlend_hyperevm の型。残り 39 は EVM でない）。

## 次に作る上位（証拠つき）
この回に、稼ぎ手がすぐ単位にできる新しい候補は **0 件**。
1. （作らない）monad の Gearbox の mEDGE：清算、1 取引で取り消せる形だが、受け取る mEDGE が同じ取引で USDC に戻らない。quantdesk に無い。換金の確かめ＝だめ（払い戻しの現金 0.03 USDC）。
2. （見るだけ）ethereum の Gearbox の ETH+ の LP の 2 市場：ETH+ が WETH に対して 約 4% 下がると 11 口座（借金 863 ETH 相当）が割れ始める。12-05 は 0 件。

## 台帳に足すべき署名
- Gearbox v3.x：LiquidateCreditAccount(address,address,address,uint256)＝0x7dfecd8419723a9d3954585a30c2a270165d70aafa146c11c1e1b88ae1439064、PartiallyLiquidateCreditAccount(address,address,address,uint256,uint256,uint256)＝0x04d7a59a828995563eaa48eb65f11b681f7fec2fb7d6bc1a5426243882f9d249（手元の keccak。実物の清算のログは 1 件も見ていない＝未確認。同じ interface の StartMultiCall・OpenCreditAccount・Execute は実物で確かめた）。

## 間違いと直し・覚え
- coverage_axes.md に 1 行足すとき、行末を CRLF にして push 前の rebase で全体が競合し、両方残して**表を二重にして push した**（dd3e5512b）。すぐ直した（e25c5ff1a、差は 1 行）。いまのファイルは LF。
- ノートの時刻の一部（18:18・18:24・18:27・18:28・18:31 と書いたもの）は見込みで、実際は 2〜3 分早い（18:16〜18:28）。
- monad の公開ノードは eth_call の時刻の上書きを断る（割れた後に清算が通るかは未確認）。
- テスト：3,929 件 通り・1 件 エラー（tests/test_fb_morpho_hold_base.py。公開 RPC を並べて読んでいる間に流した。単独で流し直して 19 件 通った）。変更は notes・requests・tools/scout_batch_gearbox31.py だけ。
- skim の道具が書いた表を別名にするとき、本体を入れ忘れて 1 回 push した（371f13afe）。すぐ足した（531b07333）。
- 作り手への数字（新しい単位ではない）：HyperEVM の WHLP の市場で先頭を取るには 12-24 の相場で 567 gwei 以上（1 件 約 0.7 HYPE）。取り分は返済の 3.5〜6.4%。
