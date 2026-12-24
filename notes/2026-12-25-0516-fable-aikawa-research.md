# 調査役（scout-fable-pc）の回のまとめ（2026-12-25 04:43〜05:16 JST）

## この回に仕分けた件数
- 流し見の当たり（続きだけ、--claim scout-fable-pc、12-25 02:27 より後）：**13,099 件**・4,021 組・37 チェーン（ledger/batch-20261225-0443-hits-fable。繰り返しの判定に使った当たりは 187,259 件）。判定：台帳にあり 3,724 組、小さい 129、公開の入口 93、確かめ済み 72、**深掘り候補 3 組** → 受領書 9 件を読んで 3 組とも「まねない」（片側の買い・自分の在庫の売り買い）。
- research の単位：見た単位 **132 本**（結果に取引なし 87 本）、拾った取引 370 件。前の回の依頼（0245、10 チェーン）の答え **97 件**を仕分け＝60 組・稼ぎ手 0。新しい 86 件（10 チェーン）は依頼 scout-fable-pc-20261225-0445-research-* に出した（答え待ち）。
- 台帳で番地がノートに無い行（scout_batch_unseen）：行 8・借り手 2。受領書 6 件を読み、作る候補 0（base の輪の裁定 1 回 約 2 ドル、optimism の llamalend の清算 残り 0.0002 ETH、pls は scout-pc が追っている）。tx_skim の未見 2 行も受領書で「まねない」。
- 前の回の答え：Seamless の LeverageManager（Ethereum、28 日・44 区間）＝印 8 件は全部 利用者の作る・戻す。**組み替えの競売 0 件＝まねない。**
- 状態の読み：ルーター・NPM 56 個（29 チェーン）、LlamaLend 83 市場・396 人（4 チェーン）、crvUSD の発行市場 9 市場・379 人、Size Credit 1,228 個。
- 合計：当たり 13,099 ＋ 受領書 120 件 ＋ 状態の読み 約 2,100 口。

## 深掘り（測った数字）
| 相手 | 何か | 測った数字 | 判定 |
|---|---|---|---|
| ethereum crvUSD の発行市場（工場 0xC9332fdC…）の 3 人：sfrxETH 0xf20317d9…（借金 220,713・health 0.1327%）、WBTC 0x544a4095…（230,462・1.28%）、tBTC 0x297bf4cd…（510,382・1.73%） | 割れれば担保ごと受け取る清算 | 今の値での「担保＋安定通貨 − 借金」は 約 10.1 万・2.6 万・6.0 万。health は利息では減らない（+60 日の試算でも 0.1327% のまま）。sfrxETH は price_oracle が 1,690 以下（今 1,804、−6.3%）で帯に入る。今の liquidate は "Not enough rekt" | **保留**（割れた時は作り手への支払いの競り。12-22 の 1 件は 6.556 ETH のうち残り 0.00007 ETH）。earners/2026-12-25-ethereum-crvusd-mint-near-zero-health |
| LlamaLend（ethereum 48・arbitrum 25・optimism 5・sonic 5 市場） | 貸し借りの清算 | health<0 は 99 人・約 177 万あるが、借金 20 枚以上の 51 人は全員 担保 0 の焦げ付き（払う額 ＞ 受け取り）。ethereum の線から 3% 以内は 24 人・約 191 万で、health は 17 日 上がる向き | 小さい 3 チェーンは**作らない**、ethereum は**保留**。protocols/llamalend-20261225-0509-factory-state-fable |
| V3 型のルーター・NPM・UniversalRouter の残り | だれでも受け取れる使い残し | 29 チェーン・番地のあった 56 個で、CASH の通貨と native は全部 0 | **まねない**（残り 0） |
| Seamless の LeverageManager（Ethereum 0x5C37EB14…） | 組み替えの競売 | 28 日で 0 件 | **まねない** |
| base 0x4450a862…→0x74a1c3bc…（借り手 0x9e4fc46a…、0xbefe9597…） | Morpho から借りる輪の裁定 | 1 回 +2.04 USDC・ガス 0.0000657 ETH、24 時間 192 回 | **まねない**（速さ勝負） |
| Size Credit（Base の 2 市場） | 期日つきの貸し借り | 借りの番号 1,228 個とも残り 0、清算の取り分 0% | **まねない**（前の回までの結論と同じ） |

追記（05:19）：crvUSD の発行市場の値下がりの日（ブロック 26,551,000〜26,570,999、20 区間中 18 区間）の Liquidate は 84 件・うち他人による清算 67 件・取り手 8 者以上。上の 3 人のうち 2 人はこの時にも別の市場で清算されていた（earners のノートに追記）。取り合いは濃い＝保留のまま。大きい 10 件の受領書とブロック 4 つも読んだ：元手なしの 6 件は 5.5〜26.3 WETH が契約に入るが、ブロック 26,558,465 では入った 13.87 ETH に対し作り手 → 提案者の支払いが 14.54 ETH＝支払いに消える形。**保留のまま、まねない寄り。**

## DefiLlama の調査（3b）
- index.json：chains_done_this_round **579／613**（前の回 557）、tvl_share_done 1.0、行 18,863、list_rows_seen 18,645／18,645、protocols_with_candidates **171**（変わらず）、次は Taraxa。
- 候補つきで番地も名前も notes・bots・requests に無い行：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。候補なしの未読 88 行は上から全部 EVM でない貸し借り（tron・solana・near・sui・stellar ほか）＝読み取り口が無く未確認のまま。
- この回に新しく済みになった 19 チェーン（jmdt〜syscoin）：EVM でない 9、chainId 不明 1、**chain_unreachable 9（sophon 14 行・superposition 10・superseed 9・swellchain 20・syscoin 6・step 4・syndicate・jmdt ほか）**。swellchain には Euler V2 と Orki（Liquity v2 型）の行があるが、中継にも tools/rpc_quick.py にも道が無く読めない。調査の表全体では chain_unreachable が 218 チェーン・2,727 行（12-24 10:35 の 143・2,075 から増えた。理由ごとの行数：adapter_unreadable 3,959・no_logs 3,566・no_module 3,297・chain_unreachable 2,727・not_evm 1,938・no_contract_on_chain 1,091・evm_no_chain_id 523・no_address 506・no_candidate 474・legal_no_touch 340・rpc_error 197・candidates 170）。
- この回に判定した行：LlamaLend の 4 チェーン（取り手あり・ただし残っている分は取れない＝上の表）。

## 次に作る上位
すぐ作れる候補は無い。保留の順：
1. **Ethereum の crvUSD の発行市場の清算**（種類＝清算。1 取引で取り消せる：crvUSD を借りる → liquidate(user, min_x) → 担保を売る → 返す。quantdesk に単位なし。換金＝WBTC は可、sfrxETH・tBTC の売り場の深さは未確認）。割れた時の残りは作り手への支払いでほぼ消える見込み。paper で「残る割合」を測るなら 3 人の health を見るだけで足りる。
2. Ethereum の LlamaLend の線に近い 24 人（利回り付きの安定通貨が 1〜2.6% 割れた時だけ）。
3. etlk の Morpho（前からの保留）。
台帳に足すべき署名：なし（Seamless の 0x1ece35fa… は利用者の作る・戻すの印で、報酬の印ではない）。

## 答え待ちの依頼（次の回の始めに読む）
- scout-fable-pc-20261225-0445-research-*（10 チェーン・86 件）。scout-fable-pc-20261225-0443-hits-*（3 チェーン・9 件。この回に公開ノードで読み終えたので、答えは読み直さなくてよい）。

## 未確認・失敗・自分の誤り
- **誤り 1**：Size Credit を、日本語のノート（「base の Size は 6 ドル」）を引かずに名札を置いて読み直した。結論は同じ。
- **誤り 2**：流し見の深掘り候補 9 件を、公開ノードで読む前に依頼にも出した（二重。サーバーの読み 9 件分のむだ）。
- LlamaLend の fraxtal、sfrxETH・tBTC の売り場、liquidate_extended の形、crvUSD の清算で支払いの少ない例があるかは未確認。
- robinhood の Beefy の harvest 3 行（7 日で各 1 件）は読んでいない。
- テスト：全体を 04:43〜05:03 に流し、4,823 通過・**1 失敗**（tests/test_min_profit_floor.py::test_all_units_with_half_rule_were_fixed。bots/fb_liq_aavefork_avalon_kaia ほか 3 単位が引っかかる。この回の変更は notes と tools の 2 本だけで、bots には触っていない＝前からの失敗）。新しい道具 2 本は py_compile と実際の読みで確かめた（テストは書いていない）。
- 名札：軸の名札 4 枚（Seamless・Size・ルーターの残り・LlamaLend）と PC のフォルダの古い 2 枚（pls-fb0950fa・ethereum-95c1e42a）は消した。
