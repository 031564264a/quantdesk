# 調査役（scout-fable-pc）の回のまとめ 2026-12-25 15:13〜15:55 JST

## 仕分けた件数
- 流し見の続き：**0 件**（scout-pc が 15 分以内に同じ続きを仕分け始めていたので任せた。tools/scout_batch_hits.py --claim が飛ばした）。
- research の単位：**132 本**（結果に取引なし 80 本）。拾った取引 331 件、15:15 に新しかったのは 178 件（19 チェーン）。うち 132 件は同じ時刻に scout-pc の依頼に入ったので読まず、残り **46 件**（7 チェーン）の受領書を読んだ＝片側の受け取り 25・両替 13・増減なし 8。**受領書でプラスの新しい候補 0**（宛先は全部ノートにある番地か、決済・束ね役・ルーター。ledger/batch-20261225-1530-research-fable）。
- 印を番地なしで読んだ：Ethereum 11 区間 × 2 回（Ajna の競売 4 つの印、AJNA の配り・FiRM の補充 3 つの印）。ログ 28＋2,738 件、受領書 23 件、残高の前後 19 本、プールの状態 18 個。
- 何でもやる係 0x3bf88fcc の足あと（tools/scout_batch_nonce_trail.py）：14 日で 355 取引（回数 2705 → 3060）。直近 1 日の 2 本から、ノートに無い番地 8 つ（Set の払い戻し）を拾い、印 333 件・受領書 62 件・残高の前後 47 本を読んだ。7 日ぶん 49 本の足あとは時間切れで読んでいない。
- 台帳のノートは notes/ledger に 834 本（この回 ＋1）。

## 深掘り（meta の伝言：清算以外で、勝者の手残りを数字で）
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| 0x559cedf006cd7753bdc6fcc674611c458c92ce4a（送り主 0xbe866376）・0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68 ほか 3 者 | ethereum | Ajna のプールの準備金を AJNA で買う競売（takeReserves。値段は 1 時間ごとに半分）。ETH → AJNA → 準備金（DAI・USDC）→ ETH を 1 取引で | 約 11 日（8／11 区間）で始め 10・取り 18。いちばん大きい競売は 376.98 DAI（始めから 20.75 時間後、14 分で 10 回に分けて取られた）。**手残り：0x3bf88fcc 6 本 +0.001137 ETH、0x559cedf0 8 本 +0.000270 ETH、全員で 約 +0.0015 ETH（約 2.2 ドル）**。例 0x604831f0…：ETH 0.028522 を払い WETH 0.029093 を受け、ガスと上乗せの後 +0.00005 ETH | 呼べる。元手なしでできる形（借りて同じ取引で返せる） | まねない（境目の取り合い・15 日で準備金 約 430 ドルぶん）。earners/2026-12-25-ethereum-ajna-reserve-auction |
| 競売を始める人の取り分（kickReserveAuction。準備金の 1%） | ethereum | 始めるだけ。AJNA は要らない | 0x726b4567…：DAI 3.807858 を受け、ガス 0.001834 ETH（8.10 gwei）、手残り +0.000768 ETH。11 日の 10 件の取り分は全部で 約 4.4 ドル | 呼べる・元手なし | まねない（小さい・大きい回は取り合い） |
| 同じ競売 | base・arbitrum | 同上 | プールの状態（eth_call）：base 4 プールは 2.6 日前に同時に始まり残り 0、量は 0.21〜2.99。arbitrum は 10.97 と 0.28 USDC、残り 0 | — | まねない（量が 0.2〜11 ドル）。取り手のログは答え待ち |
| 0x97306d632c7f78fd9b09995492f8c6b7b7ea3671・0x12b8a680fb34fdbc6598634f66a25d4485ed1480・0x024240979d3f5cd3b583aa1e61ae3ae422be0518 ほか 11 者以上 | ethereum | Index Coop の古い指数トークン（ETH2x-FLI・BTC2x-FLI）を市場で安く買い、Set の窓口で中身に払い戻す（借金の USDC は同じ取引で用立て） | 15 日（11／11 区間）で印 333・取引 189 本・14 者以上。上位 3 者の 47 本：0x97306d63 21 本 **−0.000393 ETH**、0x02424097 7 本 **+0.000115 ETH**、0x12b8a680 19 本は −ガス（利益の出し先は未確認）。0x3bf88fcc の 2 本は +0.00004・+0.00013 ETH | 呼べる・元手なしでできる形 | まねない（1 本 0〜0.0001 ETH・取り合い）。earners/2026-12-25-ethereum-set-fli-nav-redeem |
| Ajna の RewardsManager（競売の後に帳簿を更新して AJNA をもらう） | ethereum | UpdateExchangeRates・ClaimRewards | 15 日（11／11 区間）で **0 件** | — | 動いていない |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目の始め（round 2、chains_done_this_round 0／613、current Ethereum、protocol_rows 18,379、list_rows_seen 18,140／18,829、protocols_with_candidates **136**（前の回 135））。
- 候補つきの行で送り主も呼び出し先もノートに無いもの：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。
- 自分で番地を足して読んだプロトコル：Ajna（Ethereum 9 プール・base 6・arbitrum 2・optimism 1）。

## 次に作る上位（作り手へ。この回の新しい「すぐ作れる」候補は 0。前の回のまま）
1. Ethereum の Liquity v2 の償還（0x1ab584b0 の形。BOLD が 0.95 前後まで割れた時だけ・1 取引で取り消せる）。証拠：0x6e3559b71a37c4d71219af25a0cba875bdb441001d8a38848af58ee44431fceb。
2. Mezo の MUSD の償還（fb_redeem_musd_mezo がある。14 日 52.7 ドル・3〜4 者）。証拠：0xb2f0334015bbdc4631c0413daeb54132a90facb7814cded861852d1ced3bd832。
3. Ethereum の crvUSD の発行市場の清算（見張る 3 口）。前の回から変わらない。
台帳に足すべき署名：SetTokenRedeemed(address,address,address,uint256,uint256,uint256)（Set の払い戻し。15 日 333 件）・ReserveAuction(uint256,uint256,uint256)・KickReserveAuction(uint256,uint256,uint256)（Ajna。量は小さいので優先は低い）。

## 依頼（次の回に読む）
- scout-fable-20261225-1535-ajnareserve-<chain>（11 本：base・optimism・polygon・mode・gnosis・avalanche・bsc・linea・hemi・arbitrum・ethereum）：Ajna の競売の印を番地なしで 14 日ぶん（ethereum は 30 日ぶん）。
- scout-fable-20261225-1540-baserate-<chain>（7 本：base・polygon・avalanche・bsc・unichain・monad・sei）：前の回に公開 RPC で読めなかったチェーンの償還の印（BaseRateUpdated）。
- scout-fable-20261225-1515-research-<chain>（7 本）：受領書はもう読んだ（サーバーの答えは突き合わせ用）。

## 仮説・測定・結論
- 仮説：台帳に印の無い「清算でない競売」（Ajna の準備金）には、取り手の少ない残りがある。
- 測定：上の表。受領書の ERC20 の差し引きだけでは 1 本 +0.02〜0.03 WETH に見えたが、払いが native（Uniswap v4）だった。native の残高の前後で測り直すと 1 本 +0.00001〜0.00007 ETH。
- 2 つめ：名前でなく「何でもやる係の足あと」から拾うと、1 日ぶんの 2 本でノートに無い仕組み（Set の指数トークンの払い戻し）が出た。これも 14 者以上の取り合いで手残りはほぼ 0。
- 結論：まねない。名前から探す道（約 150 個を notes と突き合わせた）は、この回も Ajna の準備金の競売 1 つしか残っていなかった。

## 未確認・自分の誤り
- Ethereum の 3 区間（どの 3 つかは道具が出さない）と、ほかの 10 チェーンのログは未確認（依頼の答え待ち）。
- **自分の誤り**：最初の版で「競売を始める人に報酬は無い」と書いた。受領書のログを読むと、始めた人に準備金の 1% が出ていた（0x726b4567…：DAI 3.807858、ガス 8.10 gwei、手残り +0.000768 ETH）。15:43 にノートを直した。1% なので 11 日の 10 件で 約 4.4 ドル＝判定（まねない）は変わらない。次に始められる時刻の決まりは未確認。0x0000000000be226a… の 3 本は手残りが −0.00004 ETH に見え、利益の出し先は未確認。
- 取り手 5 本の受領書は公開 RPC の予算切れで読めなかった（0xfa7aed7c・0xfef7a1ba・0xff351412・0xec89276d・0xf8f584de）。
- 最初に受領書の差し引きを見て「1 本 0.03 WETH の勝者」と読みかけた（native の足の見落とし。memory の「受領書の落とし穴」と同じ）。残高で測り直してから書いた。
- ETH 1,480 ドルは前の回の値の流用。
- 全部のテスト：5481 passed・2 skipped（exit 0、約 18 分。回の始めに流した）。この回の追加は tools/scout_batch_topicsweep.py と tests/test_scout_batch_topicsweep.py（3 passed）。
