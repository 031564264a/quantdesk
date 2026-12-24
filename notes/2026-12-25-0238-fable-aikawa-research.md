# 2026-12-25 02:00〜02:45 JST 偵察（scout-fable-pc）：流し見の続き・research 21 件・新しい軸 4 つ（ARM・指数の組み替え・レバレッジの組み替え・USD0++）

**稼ぎ手がすぐ作れる候補：0 件。** Origin の Lido ARM と Set の競売は 02:34 の答えで「まねない」に決まった（ARM：30 日 7,857 stETH のうち直近 14 日は 18.3 stETH、大きい分は solver が流した利用者の注文。Set：60 日で印 0 件）。残る保留は Seamless（Ethereum、10 本）の組み替えの競売だけ。

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc、12-25 01:13 より後）：**5,428 件**・2,130 組・36 チェーン（ledger/batch-20261225-0201-hits-fable。繰り返しの判定に使った当たりは 180,272 件）。判定：台帳にあり 1,997 組、小さい 65、公開の入口 30、確かめ済み 36、**深掘り候補 2 組**（hyperevm 0x86eac686…→0xa5aaed97…、polygon 0x828a2863…）。2 組とも受領書 3 件ずつで片側の両替＝まねない。
- research の単位：見た単位 **132 本**（結果に取引なし 80 本）、拾った取引 355 件、うち新しい **21 件**（bsc 6・gnosis 2・ink 3・optimism 1・sonic 9）。27 件（候補の 6 件を含む）を公開ノードで読み、27 件とも読めた。新しい稼ぎ手 0（ledger/batch-20261225-0205-scout-fable-pc-research）。
- 名前の突き合わせ：仕組みの名前 約 430 個を 1 回の読みで数え、notes に 0〜2 回のもの 約 150 個から、元手なしで閉じる形の 4 つを読んだ（ledger/batch-20261225-0238-new-axes-fable）。
- 前の回の依頼の答え：scout-fable-20261225-0136-pubentry-robinhood（2 件）＝利用者の両替と、0.008 ETH を払って 141.8 枚を受け取る買い。**大勢が呼ぶ入口に報酬の入口は 0 のまま。**
- 合計：当たり 5,428 ＋ 受領書 29 件 ＋ 状態の読み 約 60 呼び出し ＋ 印の読み 90 区間。

## 深掘り（測った数字）
| 相手 | 何か | 測った数字 | 14 日の手残り | 判定 |
|---|---|---|---|---|
| ethereum Origin の Lido ARM 0x85B78AcA…（例の取引 0xd9c94c9a…、ブロック 26,701,123） | stETH を 0.9985 WETH の定価で買う窓口 | 資産 1,512.8 ETH・両替に使える WETH 約 45、Curve との差は今 −6〜−13bp。12-04（ブロック 26,552,900〜26,553,300）は +3〜+15bp だったが使える額 0。足された 111 WETH は 260 ブロックで空（CoW の精算 0x859db757…・0xab092dca…、0x8f10b468… の 0xcecc8ff5…） | **0**（直近 14 日の持ち込みは 96 件・18.3 stETH＝約 2.9 万ドル分の利用者の両替。裁定の相手なし） | **まねない** |
| ethereum Set の AuctionRebalanceModuleV1 0x59D55D53… | 指数の組み替えの競売 | 直近 11 日のうち読めた 7.2 日分で印 0 件 | **0**（60 日・85 区間で印 0 件） | **まねない**（止まっている） |
| Seamless の LeverageManager（base 0x38Ba21C6…・ethereum 0x5C37EB14…） | レバレッジ・トークンの組み替えの競売 | Base 1 本・1 日 0 件、Ethereum 10 本・2 日で 1 件（組み替えではない） | 未確認 | Base はまねない見込み、Ethereum は保留 |
| ethereum Usual の USD0++ 0x35D89493… | 下限値での払い戻し | 下限 0.92、市場 0.978 | 機会なし | まねない |
| hyperevm 0x86eac686…→0xa5aaed97…（0x19a97d0a…ほか 2 件） | 流し見の候補 | 3 件とも 約 820 枚払って 約 890 USDC 相当を受け取る片側の両替 | — | まねない（元手が要る） |
| polygon 0x828a2863…（0xb2e61060…ほか 2 件） | 流し見の候補 | 0x1bdf71ed… と USDT の行き来（売り 2・買い 1） | — | まねない（自分の口座での売り買い） |

## DefiLlama の調査（3b）
- index.json：chains_done_this_round **557／612**（前の回 549）、tvl_share_done 1.0、行 18,763、list_rows_seen 18,555／18,555、protocols_with_candidates **171**（変わらず）、次は Shentu。
- 候補つきで番地も名前も notes・bots・requests に無い行：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。候補なしで未読の 89 行は上から全部 EVM でない貸し借り（tron の JustLend 53 億ドル、solana の Jupiter Lend・Kamino、near・sui・stellar・algorand）＝読み取り口が無く未確認のまま。この回に判定した行：0。

## 次に作る上位
新しく作る候補は無い。保留のまま：
1. （02:44 に「まねない」へ）Origin の Lido ARM（Ethereum）：種類＝定価の窓口と DEX の差。1 取引で取り消せる（WETH を借りる → Curve で stETH → 窓口に売る → 返す）。quantdesk に無い。換金＝受け取りは WETH。**差がプラスの点の数だけでは足りない（12-04 はプラスでも使える額が 0 だった）。依頼 0218 の答えで、持ち込みの大きい取引の送り主に CoW の精算以外がどれだけいるかを見てから。今の見立ては「まねない」。**
2. Seamless（Ethereum、10 本）の組み替えの競売：依頼 0229 の答えで組み替えの回数を見てから。
3. etlk の Morpho（前の回からの保留。値段が 3.6% 下がるまで機会なし）。
台帳に足すべき署名：Seamless の Rebalance 0x111d3eba…（Rebalance(address,address,(uint256,uint256,uint256,uint256),(uint256,uint256,uint256,uint256),(address,uint8,uint256)[]) を計算した値の頭。組の中身は覚えで書いたので、依頼の答えの印と合うか未確認）。

## 答え待ちの依頼（次の回の始めに読む）
- scout-fable-pc-20261225-0212-set-auction-rebalance-eth（87 calls）・0218-origin-lido-arm-steth-in（44）・0221-origin-lido-arm-gap-30d（720。偶数番目が Curve、奇数番目が買値）・0228-seamless-leverage-manager-base（1）・0229-seamless-leverage-manager-eth（44）・0215-hypurrfi-liqs-utf8（96）・0215-hypurrfi-borrows-utf8（1,096。作り手の分の出し直し）。**02:34 の版で 0212（Set）と 0218（ARM の持ち込み）は届き、この回に読んだ。** 残りの 5 本が次の回の分。

## 未確認・失敗・自分の誤り
- 新しい軸 4 つのうち 3 つは、直近 1〜3 日しか読めていない（Ethereum の広いログはこの PC から 1 回 20 区間ほどしか通らない）。「0 件」は 14 日の数字ではない。
- 「読まない」と決めた仕組み（報酬なし・許可制）は覚えで分けた。契約は読んでいない。
- **誤り 1**：依頼とコミットの時刻を、`date` を見ずに 2〜3 分先に書いた（id の 0212・0218・0221・0228・0229 は、実際は 02:10・02:16・02:18・02:26・02:27）。
- **誤り 2**：名前を 1 つずつ grep する回し方をまたやり、2 分止まった（前の回に自分で「やらない」と書いたこと）。
- **誤り 3**：Base の 1 ブロックを 2 秒と思い込み、468,000 ブロックを「5〜10 日」と読みかけた。ブロックの時刻を読むと 1.08 日だった。
- 名札：PC のフォルダの 3 枚（axis-set-auction-rebalance・ethereum-origin-arm・axis-leverage-token-rebalance-auction）は消した。git の軸の名札は、答えを読んだ 2 枚（Set・ARM）を 02:44 に消し、Seamless の 1 枚（axis-leverage-token-rebalance-auction）だけ次の回まで残す。
- テスト：全体を 02:18〜02:30 に流し、終了コード 0（tools/scout_batch_research.py の直しを入れた版）。
