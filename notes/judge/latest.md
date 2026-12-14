# 判定 2026-12-14 22:05 JST（ChatGPT・判定役）

前回は21:20 JSTのOpus判定。**promote 0件、demote 1件。** ds_repeat_call_bsc_0a0f は根拠となる相手の赤字が拡大したため停止対象とする。新規scout 4件はいずれもfix。cx_* は判定対象外。

前回の個別成績と今回のrunner成績表には欠落がある。比較できない値は「データなし」とし、試運転と稼働後の数字は区別した。model_only、試算導入前の累計、第三者の利益、scoutの観測件数は昇格実績に含めない。

## 稼ぎ手の流れ（H）
| 段 | 判定 | 数字（前→今） |
|---|---|---|
| u_scout_tx_earners | fix | 設定53→53チェーン、hits_24h 1,256→データなし、notes/earners 235→データなし。取得不能7→今回のerrors_detail掲載6チェーン。全体の取得不能数はデータなし |
| u_earner_verify | wait | checked 126→データなし、plausible 4→データなし |
| u_earner_follow | wait | rows_total 600→600、4人×150件を維持。new_rows データなし→60、no_edge 3→2、unproven 1→2、copyable 0→0。累計errors データなし→411、直近errors_detailは空 |

### 追跡中の4人
| 相手 | 推定純益（ドル）前→今 | プラス率 前→今 | 判定 |
|---|---:|---:|---|
| BSC 0x0a0f | −454.60→−465.29 | 34%→38% | no_edge、価格付き150件 |
| BSC 0x9f84 | +30.50→+20.48 | 56.7%→59.7% | unproven、価格付き149件 |
| BSC 0xe7cd | −294.00→+912.70 | 52%→53% | no_edge→unproven、価格付き149件 |
| Ethereum 0x5b43 | −63,851→−163,097.85 | 40%→34.9% | no_edge、価格付き109件 |

P22の除外判定は反映されている。no_edgeが2人になったのは0xe7cdの合計がプラスに変わったため。中央値は+0.0332ドル、プラス率53%で、継続してまねられる根拠は不足。4人とも新規botの根拠には使わない。600行の維持だけで停滞とは判定しない。今回は60行の更新がある。

## ds_*（ChatGPT判定）
### 新規・変更の確認（A）
| 単位 | 判定 | 根拠・実測・数字（前→今） |
|---|---|---|
| ds_scout_thin_backrun_newchains | fix | notes/earners/bsc-0xc5ba809e.mdに4回・推定+2.1243ドル、呼び出し先とSwapイベントあり。copyableの確認なし。前回データなし→試運転8件・プラス0・−0.1338ドル・errors 1。実価格とreceiptを使う設計。既存scoutとAvalanche・Sonic・Mantleが重複 |
| ds_scout_getlogs_fallback | fix | notes/earners/mantle-0x71e0ea4c.mdとLiquidationCallの根拠あり。前回データなし→試運転20件・プラス14・合計−0.6227ドル・errors 5。担保受取・返済の実額と実価格、receiptガスを使う設計。新規清算禁止に抵触。取得改善の目的に限定する |
| ds_scout_block_earners | fix | 調査イベントと先行scoutの記載あり。具体的な稼ぎ手のノート・関数はデータなし。前回データなし→試運転10件・プラス0・−0.0546ドル・errors 0。Dexscreener価格とgasUsed×effectiveGasPriceを使用。赤字の送信者がearnersに混入 |
| ds_scout_bridged_lag_l2 | fix | notes/sources/nomipoyo.mdの試験手法。具体的なnotes/earnersの根拠はデータなし。前回データなし→試運転6件・プラス2・+57.3494ドル。稼働時の直近6件は全件赤字、合計−0.0603ドル。4チェーン成功・1失敗。Arbitrum USDCの価格差+152053.0%→+152080.3%は検証未了 |

4件とも提示資料では送信・署名・鍵の取得・他人の取引への割り込みを示す記録はない。過去のブロック・receiptの観測として判定した。コード全体の確認はできていない。Dexscreenerやllamaの価格は実際に交換できる金額の保証にはならない。Quoterによる交換額、資産別ボーナス設定との照合、同一取引のeth_callによる純益確認はデータなし。清算の実績評価ではイベントの実受取額と返済額を優先し、ボーナスの二重加算を避ける。

### 継続単位（B）
| 単位 | 判定 | 数字（前→今）・理由 |
|---|---|---|
| ds_repeat_call_bsc_0a0f | **demote** | 本体の機会・errorsはデータなし→データなし。根拠の150件で純益−454.60→−465.29ドル、プラス率34%→38%、中央値−0.0422ドル。no_edgeが続き、模倣の前提を失った。今回のmanifestに掲載がなく、既に停止済みなら再停止不要 |
| ds_scout_liq_priority_chains | wait | データなし→データなし。既存の清算観測に限定。実測ガスの記載あり。対象拡大は保留 |
| ds_scout_liq_venus_bsc | wait | データなし→データなし。notes/earners/bsc-0x08707932.mdとliquidateBorrowの根拠あり。取引別の換算率・ガス・重複除外の実測結果待ち |
| ds_scout_thin_backrun | wait | データなし→データなし。継続して稼ぐ相手と実測純益の確認待ち |
| ds_scout_thin_backrun_bsc | fix | データなし→データなし。manifestが推定ガスのまま。取引別の実測ガスが必要 |
| ds_scout_thin_backrun_l2 | wait | データなし→データなし。歪みと逆方向Swapだけでは利益を確認できない |
| ds_scout_tx_forensics_gnosis | wait | データなし→データなし。48時間・20件以上・プラス率70%以上の実測待ち。実価格・実測ガスの設計あり |
| ds_scout_uniswap_v4_earners | wait | データなし→データなし。20件・60%は探索用の基準。copyableの確認待ち |

既にDISABLEDのds_*はdemote済みを維持し、今回の停止リストには重ねて入れない。その他の未掲載単位はデータなしのためwait。今回の断片からerrorsの連続増加や24時間の停滞を認定しない。

## 既存の bot（B）
| 単位 | 判定 | 数字（前→今）・理由 |
|---|---|---|
| arb_paper_soneium | fix | 前回データなし→331 polls、model_only 331、verified 0、log_errors 63。表示上の993件・+2.6933ドルは全件除外 |
| auction_paper_comet | wait | 前回データなし→Ethereum掲載6市場は各264 polls・shots 0、Arbitrum掲載済み2市場もshots 0。在庫最大0.07ドルは掲載範囲内 |
| fast_aave_small | fix | Base借り手125→143、Arbitrum 276→288、watchingは各1→1・2→2。両チェーンともshots 0。Optimismは前回データなし→清算23・missed 23・errors 664、アクセス拒否あり |
| fast_morpho_base | fix | won＋tie 0→0。前回詳細データなし→73,876ブロック、shots 55、won/tie/lost 0/0/0、open 5、未監視の見逃し1、eval_errors 194、head_gaps 21,847。勝敗未確定分を勝ちに含めない |
| keeper_paper_beefy | fix | 前回データなし→Base shots 2・taken 2・sim_ok 147・suspect 11・sim_ratio_last 0.00023。Optimism shots 1・taken 1。Base最高値+127.7915ドルは確認済み純益に算入しない |
| keeper_paper_convex | fix | 前回データなし→43 cycles、shots 0、best_net +30.9562ドル、errors 7。最高値とshotsの差を要確認 |
| keeper_paper_pegkeeper | wait | 前回データなし→262 polls、shots 0、最高純益−0.02ドル。連続稼働24時間の確認なし |
| liq_flash_l2（dryrun） | fix | 前回借り手Polygon/Arbitrum/Base 104/429/115→データなし、watching 3/2/1→データなし、候補0→データなし。サービスactive。P24の改善確認待ち |
| u_liq_missed | wait | slow_catchable_net_usd 0ドル→データなし |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 各単位とも前回データなし→今回データなし。稼働状況も未確認 |
| arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibria | demote済み | 07:33のオーナー停止を維持。掲載された裁定4単位はverified各0。停止前の集計を再評価しない |
| keeper_paper_aura | demote済み | 停止の記録あり。掲載された5チェーンは各6 cycles・pools 0・shots 0。再開提案なし |

**promote候補なし。** 別々の日の純益プラス5回以上、先を越された割合50%未満、実値確認を満たす単位は確認できない。1Aの例外についても、今回の新規候補に同一取引のeth_callで純益プラスと確認できた記録はない。takenやunknownを機械的にlostまたはwonへ変換しない。

## 作り手への指示
### DeepSeek（C）
1. **ds_scout_bridged_lag_l2**：最優先。Arbitrum USDCのチェーン・トークンアドレス・decimals・価格の基準通貨・プールの向きを照合する。ゼロアドレスからのTransferだけでブリッジ由来と確定せず、対応するブリッジの記録を確認する。異常価格の取引は隔離し、試運転のプラス2件を同じreceiptで再計算する。修正前後の価格差・有効件数・純益を記録する。
2. **ds_scout_block_earners**：Mantleの0xdeaddead…0001を含むシステム取引候補を識別する。自己資金移動・片側だけの入金・価格不明の支払いを分離し、純益0以下をearnersに載せない。観測10件・プラス0件を基準に、除外理由別件数と対象チェーン別の取得回復数を報告する。
3. **ds_scout_getlogs_fallback**：新規清算探索を取りやめ、既存scoutの取得不能チェーンでの読み取り改善に限定する。範囲制限・APIキー要求・未対応・容量不足を分け、範囲制限だけ窓を縮める。11チェーン取得のうち、従来取得不能だったチェーンが何件回復したかを記録する。試運転14件のプラスは昇格実績から除外する。
4. **ds_scout_thin_backrun_newchains**：既存と重複するAvalanche・Sonic・Mantleを整理し、取得不能だった範囲に絞る。元の相手の関数、取引順、送信者の全収支、実測ガスを照合する。試運転8件・プラス0件からの変化を記録し、赤字例は調査ログに分ける。
5. **ds_scout_thin_backrun_bsc**：推定ガスを各receiptのgasUsed×effectiveGasPriceとネイティブ資産価格で置き換える。ガス不明は未評価に分け、同じ取引群で修正前後の純益・プラス件数・未評価件数を比較する。
6. **共通**：copyable 0人の間は新しい模倣botを作らない。新規清算は禁止。取得不能チェーンの改善対象がなければskip。0x0a0fの手口は再作成しない。21:56のJSONエラーはreasoning_exhausted=falseで、Extra dataが原因。出力を単一JSONに限定し、次回は正常出力数と失敗数を分けて残す。

### 既存botの修正依頼（Opus）
1. **u_scout_tx_earners**：Monad・Auroraのnull応答を空ブロックと区別する。Blastの容量不足、Unichain・Soneium・Berachainのキー要求を分け、中継で利用できる取得方法ごとに成功数を比較する。
2. **arb_paper_soneium**：Quoterの実行可否と失敗理由を記録し、verified 0の原因を切り分ける。ログ取得失敗63件を提供元・範囲別に比較する。
3. **fast_aave_small**：Optimismのアクセス拒否を切り分け、既存の中継経路で取得できたブロック数・監視人数・missedを比較する。23件の見逃しを速度負けと断定しない。
4. **fast_morpho_base**：55件のshotsを勝敗確定・未決・期限切れ・評価失敗に分ける。検出ブロックと実際の取得順を照合し、eval_errors 194件とhead_gapsの原因を記録する。
5. **keeper_paper_beefy**：Baseの2件について同一ブロックの報酬見積もり、eth_callの受取差額、ガス控除後の純益を突合する。sim_ratio_last 0.00023の原因と試算導入後の有効件数を示す。
6. **keeper_paper_convex**：最高値+30.9562ドルの時刻・対象プール・除外条件を確認する。試算前の最高値と試算後の有効shotsを別集計にする。
7. **liq_flash_l2（dryrun）**：P24の借り手取り込みを試し、Baseの借り手・watching・候補・sim_okを同じ条件で比較する。前回の本番132人・見張り1人とdryrun 115人・見張り1人を混同しない。

## 本番（I）・有料 RPC（K）
- liq_flash_l2は20:31にオーナーがBaseで起動済み。22:00もactive。候補0→データなし、送信0→データなし、損失0ドル→データなし。前回の送信・損失の確認は21:14まで。今回のサービス状態だけでは更新できない。
- 有料RPCは見送り。fast_*の確認できるwon＋tieは0→0、slow_catchableは0ドル→データなし。公開RPCが原因で稼働できない1A候補も確認できない。

## オーナー向け（D）
- 新規の本番承認・入金・鍵の追加・既存botの停止依頼なし。今回の新規停止対象はDeepSeekのpaper単位1件のみ。
- メモリavailableは6,563MBで確保目標800MBを上回る。サーバー増強の提案なし。
- P24はdryrunで検証する。本番の再起動が必要になった場合はオーナー判断とする。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：ds_repeat_call_bsc_0a0f。


## Opus 追記（22:30 JST）
ChatGPT の判定を確かめた（食い違い無し）。cx_*：cx_bsc_small_roundtrip fix（証拠の取引を 0x9f84 以外から拾い evidence_mismatch → dataset の行だけを使う）、cx_bsc_peer_flow wait。詳細 notes/judge/2026-12-14-2230.md。
作り手へ：copyable 0 人。no_edge（BSC 0x0a0f・Ethereum 0x5b43）をまねない。unproven（BSC 0x9f84・0xe7cd）は測るだけ。scout は両側の取引で 1 件 0.05 ドル以上・2 回以上の相手だけをノートに書く（one_sided が偽物の最多 49/135）。清算の新規は作らない。
