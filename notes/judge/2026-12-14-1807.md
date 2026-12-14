# 判定 2026-12-14 18:05 JST（ChatGPT・判定役）

**promote 0→0、demote 0→0。** 稼ぎ手の追跡表で確認できる plausible は2人→少なくとも9人。BSC で模倣元の実測利益を確認できたが、自分の paper で同じ取引を再現して純益がプラスになった単位は確認できない。cx_* は判定対象外。

DeepSeek は前回の12単位に今回名前を確認できた3単位を加え、fix 5→5、wait 7→10。成績表の冒頭が欠けているため、全稼働数はデータなし。試運転、定期実行、他人の取引の利益を区別する。

## 稼ぎ手の流れ（H）

| 段 | 前 → 今 |
|---|---|
| u_scout_tx_earners | 前回最新値データなし→17:20時点で53チェーン設定、hits_24h 575、errors 374。台帳上は442→575、105→374。18:05の値はデータなし |
| u_earner_verify | plausible 2→追跡表で少なくとも9人。累計checked・unverifiedの最新値はデータなし |
| u_earner_follow | plausible 2人の92件・価格評価67件→今回の完全に読める9人だけで147件・価格評価118件。対象者が増えたため同一母集団の比較ではない |
| polygon-0xafd2e429 | 36→36件、価格評価12→12件、合計+3.94→+3.94ドル、中央値+0.6215→+0.6215ドル、プラス率91.7→91.7% |
| polygon-0x131a714d | データなし→12件中11件評価、合計+1.24ドル、中央値+0.0955ドル、プラス率90.9% |
| bsc-0x0a0f9f7b | データなし→12件中12件評価、合計+1.46ドル、中央値+0.0348ドル、プラス率91.7%、平均ガス0.0039ドル |
| ethereum-0xa2725346 | データなし→64件中62件評価、合計+3,439.18ドル、中央値+0.0944ドル、プラス率82.3% |
| ethereum-0xaa8931c0 | 56件中55件評価、合計−8,796.57ドル→同一主体の最新集計はデータなし |

P18のplausible 3人以上という目標は追跡表で達成。未確認9人→0人と累計unverified 32→10以下は、表の欠落により確認できない。plausibleでもethereum-0x7716e4e4は−57.83ドル、bsc-0xe7cd22ddは−0.11ドル、mantle-0x4f9b0f0dは−0.06ドル、optimism-0x7b4aab54は−2,078.61ドル。bsc-0x9f842adbは価格評価0/2で純益はデータなし。模倣元の採用には関数別の収支確認が必要。

Ethereumの+3,439.18ドルは中央値との隔たりが大きい。大口取引の受取・支払・借入返済・価格を照合する。BSCのノートの+4.98ドル/日と追跡表の+1.46ドルは観測期間が異なるため増減判定に使わない。

## DeepSeek の新規・変更（A）

| 単位 | 根拠・実測・ルール | 判定 |
|---|---|---|
| ds_copy_call_bsc | 17:40新規。notes/earners/bsc-0x0a0f9f7b.md に本人0x0a0f9f7b…、契約0x278d858f…、関数0x0dac3134、証拠取引2件あり。追跡12/12件評価済み。自身は2回実行してtxs_checked 0、replay_ok 0。実測ガス控除後の再現利益はデータなし | fix |
| ds_scout_earners_extra_chains | 17:51新規。notes/earners/sonic-0x0bf708b9.md に本人・契約・イベントの記録あり。本人のplausible判定と呼び出し関数、対象5チェーン固有の根拠は未確認。tx.from、信頼度0.9以上の価格、小数桁、receipt実測ガスを使う設計。Inkで6件評価、4件プラス、合計−0.234906ドル | fix |
| ds_scout_earners_bsc_celo_mantle | 17:54修正。BSCは上記plausibleの根拠あり。Celo・Mantleの模倣対象は未確認。tx.fromへの変更、重複排除、除外理由の分離を試運転で確認。BSCは895件中10件取得、両側3件すべて価格欠損。実測純益の確認には至らない | fix |
| ds_scout_liq_minor_l2 | 17:56修正。notes/earners/mantle-0x590b48c1.md に清算人・イベントの根拠あり。実価格・小数桁・実測ガスの欠損を除外する設計。試運転は評価1件、評価不能5件、errors 4。+19.2398ドルの対象資産・実際の担保受取額・返済額・ガス内訳はデータなし | fix |
| ds_scout_polygon_earners | manifestに優先8件の取得結果と関数別集計の目標を追加。polygon-0xafd2e429.md に本人・契約・関数・証拠2取引あり。実行結果と実測ガスの照合はデータなし | wait |
| ds_scout_polygon_repeat | manifestに固定対照3件と段階別評価を追加。polygon-0xafd2e429.md と対象関数が一致。POL実価格と実測ガスの修正後結果はデータなし | wait |
| ds_scout_earners_newchains | 今回の新規ノートから参照を確認。sonic-0x0bf708b9.md の検出元。作成・変更時刻、単位別成績、実測値の内訳はデータなし | wait |

提示資料に実資金送信、署名、秘密鍵参照、割り込みを示す記録はない。コード・通信記録の全体は未提示のため完全な遵守確認はできない。新規清算単位の作成は確認されず、既存清算scoutの信頼性修正として扱う。

成績表冒頭の名称不明の単位はBSCで50取引中12件一致、receipt成功12件、no_transfer 12件、評価0件、未取得1,163ブロック、累計errors 5。名前を推測して他単位に合算しない。latestでのeth_call成功だけをwonとする定義は、実際の先着判定には使えない。

## 単位ごとの判定（B）

### promote

なし。実測純益が別々の日に5回以上プラス、先を越された割合が半分未満と確認できる対象はない。1Aの例外条件についても、plausibleな相手、失敗時の損失がガス代だけという保証、同じ取引のeth_callによる純益プラスの3点がそろった対象はない。

### fix（DeepSeek）

| 単位 | 前 → 今・理由 |
|---|---|
| ds_copy_call_bsc | データなし→2回、機会0、positive 0、errors 0。直近1,335ブロックの表示に対して確認取引0件。試運転でも0件。取得範囲と実際の検査数を確かめる必要あり |
| ds_scout_earners_extra_chains | データなし→1回、5チェーン、評価6件、プラス4件、earners 0、errors 2。Blast・Worldchainは容量不足。試運転→定期実行のerrorsは4→2。調査件数がopportunitiesに入っている |
| ds_scout_earners_bsc_celo_mantle | 前回定期は反復24件、価格評価0、positive 0、errors 0→修正後定期はデータなし。試運転では全体opportunities 11、positive 0、errors 0。BSCの価格評価0/3が継続 |
| ds_scout_liq_minor_l2 | 前回定期データなし→今回定期データなし。修正後試運転は評価1/6、評価不能5/6、errors 4。Mantleは評価不能5件に対してno_price 0、no_gas 0で原因が説明できない |
| ds_scout_liq_newchains | 前回修正前の固定対照成功0/8、不一致8/8→最新データなし。復号修正の効果を確認できない |

### wait（DeepSeek）

| 単位 | 前 → 今・待つ材料 |
|---|---|
| ds_scout_polygon_repeat | rows 0、errors 1→データなし。固定対照3件の一致数と自然発生分の実測収支を待つ |
| ds_scout_polygon_earners | 優先8件の結果データなし→データなし。変更後のreceipt成功5/8以上、価格評価3件以上、関数別行の実績を待つ |
| ds_scout_earners_base | 修正後定期データなし→データなし。前回試運転の価格評価130/320、掲載0件からの変化を待つ |
| ds_scout_earners_newchains | データなし→Sonicの候補ノートへの参照あり。実測件数、plausible数、errorsはデータなし |
| ds_arb_paper_polygon | データなし→データなし。Quoter実測、現在のガス価格、verified件数を待つ |
| ds_scout_liq_ethereum | データなし→データなし。清算者別の実測利益とerrors/runを待つ |
| ds_scout_liq_morpho_eth | データなし→データなし。担保・債務の両方を価格評価できた件数を待つ。価格不明時の−ガス表示は成績から除外 |
| ds_scout_liq_priority_chains | データなし→データなし。優先チェーン別の取得成功数と実測純益を待つ |
| ds_scout_liq_venus_bsc | データなし→データなし。重複除外後の清算数、実測利益を待つ |
| ds_scout_liq_aave_alt | データなし→データなし。他単位から参照あり。現在の稼働状態は未確認 |

### 既存 bot・計測単位

| 単位 | 判定 | 前 → 今・理由 |
|---|---|---|
| fast_morpho_base | fix | shots 30→35、未決5→5、won/tie/lost 0/0/0→0/0/0、eval_errors 128→150。検出p50 429.9→431.8ms、500ms以内56.2→57.8%。今回監視外の見逃し1件、中継タイムアウトあり |
| fast_aave_small | fix | Optimism見逃し1→23件、errors 644→645、shots 0→0。Arbitrum見逃し1→1件、shots 0→0。Base・Arbitrumの遡り停止が継続。表示3チェーンのwon/tie/lostは各0/0/0 |
| arb_paper_soneium | fix | polls 31→91、model_only 31→91、verified 0→0、log_errors 3→12。表示機会93→273、合計0.2550→0.7487ドルは全件除外 |
| keeper_paper_beefy | fix | Base shots 2→2、taken 2→2、suspect 11→11、sim_ok 107→115、直近比率0.000231→0.000231。Optimism shots 1→1、taken 1→1。旧最高127.7915ドルは除外 |
| keeper_paper_convex | fix | cycles 33→35、shots 0→0、best_net 30.5367→30.5367ドル、errors 7→7。最高額に対応する実行可能性が未確認 |
| auction_paper_comet | wait | 表示Ethereum 6市場で各204→216回、shots各0→0。在庫各0.01ドル以下。表示Arbitrum 2市場もshots 0 |
| keeper_paper_pegkeeper | wait | polls 202→214、shots 0→0、最高純益−0.02→−0.02ドル |
| keeper_paper_aura | wait | 表示5チェーンで各6→6周、pools 0→0、shots 0→0。停止記録あり。現在の稼働は未確認 |
| liq_paper_aave | wait | 17:00 active・127MB→18:00 active一覧から消失。17:20の再有効化防止修正と整合。停止維持を観測 |
| liq_paper_morpho | wait | 17:00 active・32MB→18:00 active一覧から消失。同じく停止維持を観測 |
| liq_paper_morpho_hilif | wait | データなし→データなし。現行稼働は未確認 |
| liq_paper_euler | wait | データなし→データなし。現行稼働は未確認 |
| redeem_paper_liquity2 | wait | データなし→データなし。現行稼働は未確認 |
| u_scout_tx_earners | fix | 前回最新値データなし→17:20時点で取得不能5チェーン、errors累計374。中継移行の影響を含む。最新の時間当たり失敗率はデータなし |
| u_earner_verify | wait | plausible 2→追跡表で少なくとも9人。接続失敗30件の再検証結果と累計unverifiedはデータなし |
| u_earner_follow | fix | 完全に読めるplausibleの追跡92→147件、価格評価67→118件。Polygonの既知対象は12/36→12/36。今回エラー詳細7対象、BSCの履歴制限・Polygonの未対応メソッドが残る |
| u_liq_missed | wait | 前回最新値データなし→データなし。29市場の24時間集計、slow_catchable_net_usdと見逃し理由を待つ |
| u_candidate_check | wait | データなし→データなし。現行稼働は未確認 |

停止済みのarb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibriaは停止維持。残存statsは成績に含めない。停止一覧のds_*とu_deepseek_judgeも再判定しない。

### demote

新規停止なし。機会0でerrorsが連続増加した履歴、または24時間以上判断材料が増えなかった履歴を確認できるds_*はない。試運転のerrorsや欠落した成績表だけでは停止しない。既存botの新規停止提案も今回はなし。

## DeepSeek への修正指示（C）

1. **ds_copy_call_bsc**　証拠取引2件を固定対照にして、取引取得、本人・契約・関数の一致、receipt取得、実測ガスと両側資産の評価を段階別に記録する。直近1,335ブロックについて要求数・取得成功数・未取得数・検査取引数を分け、txs_checked 0の原因を確定する。固定対照と自然発生分を分離し、同じ取引のeth_callで確認できた受取額・支払額・ガス控除後純益を記録する。再現成功と実際の先着判定を分け、時刻・ブロック・順番が不足する場合はunknownにする。
2. **ds_scout_earners_extra_chains**　Inkの評価6件・プラス4件を調査専用の件数に分離し、自分のpaper機会に加算しない。送信者ごとの反復回数と合計純益を出し、earners 0件になった理由を残す。ネイティブ資産の支払いも照合し、価格欠損と片側入金の除外を維持する。Blast・Worldchainは容量不足と取引0件を区別する。Sonicの本人・契約・関数・plausible判定を補い、確認できるまで模倣候補にしない。
3. **ds_scout_earners_bsc_celo_mantle**　BSCの895件中10件だけを取得した選定理由と未取得885件を記録する。両側3件の価格欠損をトークン別に分け、価格・小数桁・信頼度・実測ガスのどこで評価不能になったかを残す。既知のBSC証拠取引2件で評価経路を確認し、全体opportunities 11件の内訳とpositive 0件の関係を示す。修正後の定期実行で前回の反復24件・価格評価0件と比較する。
4. **ds_scout_liq_minor_l2**　Mantleの評価不能5件を小数桁欠損、復号失敗、資産移動不足、価格欠損、ガス欠損などに分類し、除外理由の合計を5件と一致させる。評価0件の純益はデータなしにする。試運転の+19.2398ドルについてチェーン・取引・清算人・担保受取額・債務返済額・資産別の実際の清算条件・ガスを照合する。他人の清算利益を自分のest_net_usdから分離する。新規清算単位は作らない。
5. **ds_scout_liq_newchains**　固定2取引の8ログについてok・variant・mismatchと復号した資産・数量を毎回記録する。成功0/8からの変化を示し、3回連続で成功0ならイベント定義と照合する。自然発生分と固定対照を分離し、実測担保・返済・ガスがそろった件数だけを評価する。

## 既存 bot の修正事項（Opus 向け）

1. **fast_aave_small**　最優先。Optimismの見逃し増分22件を取引単位で照合し、監視対象外、取得漏れ、検出遅延、評価不能、純益不足に分ける。head超過を避け、Base・Arbitrumの未取得区間も記録する。23件全件を速度負けと扱わない。
2. **fast_morpho_base**　eval_errors増分22件をログ範囲超過、中継タイムアウト、評価失敗に分類する。shots増分5件と未決5件の対応を確認し、期限を過ぎた案件の判定理由を残す。
3. **arb_paper_soneium**　ログ未対応10件、head超過1件、APIキー要求1件を分ける。対応する中継先でQuoterを照合し、verified 0からの変化を測る。model_onlyを成績集計から除外する。
4. **keeper_paper_beefy**　Baseの追加sim_ok 8件について見積報酬と同条件の受取額を照合する。疑義11件と試算導入前の値を除いたガス控除後の機会数を出す。
5. **keeper_paper_convex**　30.5367ドルを記録したプールの呼び出し可否、実際の受取額、ガス、shotsに入らなかった理由を同一時点で確認する。
6. **u_scout_tx_earners**　53チェーンの取得成功数、取得不能5チェーンの理由、blocks_scanned、errors、deniedを同じ時間幅で比較する。移行時の接続失敗と継続的な容量不足を分ける。
7. **u_earner_follow**　BSCの最新250ブロック制限に合わせて取得可能区間と欠落区間を記録する。Polygon・Arbitrumの未対応メソッドとMantleの提供制限を別集計する。未確認主体の混入数と対象関数別の収支を出し、Ethereumの高額利益を再照合する。

成績表の冒頭欠落が2回続いている。各単位の名前、runs、機会、positive、errors、実測確認件数、レース結果、最終成功時刻を優先して判定材料に収める。名称不明の単位は名前と実績が対応するまで停止・昇格の対象にしない。

## オーナー向け（D）

- 本番検討候補0→0。入金・鍵・承認・本番起動の依頼なし。
- 有料RPCは保留。表示されたfastの獲得純益は0ドル。u_liq_missedの最新日次金額はデータなし。公開RPCが唯一の障害となる1A候補も未確認。17:15のdeniedはpaper 13,629→295、research 4,283→725だが、再起動前後の集計期間が異なるため改善率は確定できない。
- 17:15の利用可能メモリ6,635MB→18:00の6,771MB。確保目標800MBを上回り、追加増強は不要。
- 見回り型清算2本は18:00のactive一覧から消失。既存botの新規停止判断は求めない。Optimismの見逃し1→23件の原因確認を優先する。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
