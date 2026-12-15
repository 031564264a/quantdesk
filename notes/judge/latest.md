# 判定 2026-12-15 12:05 JST（ChatGPT・判定役）
前回 11:20 JST → 今回 12:05 JST。promote 0→0、本番検討候補 0→0。今回の ds_ 停止提案は 0 件。cx_ は Opus の判定対象につき採点しない。成績表が途中で切れている単位は、確認できた数字だけで判定した。

## 漏斗（11:20 → 12:05）
- scout hits_24h 3,692→データなし。
- verify 累計 checked 452→データなし、plausible 17→データなし。
- follow rows 3,018→データなし、追跡 86→データなし、no_edge 29→28（今回の掲載リスト）、unproven 56→データなし、copyable 1→1。
- copyable は引き続き sonic-0x63b7028a のみ。価格付き 25 件・+15.39 ドル・プラス率 76% は参照元の成績。当方の利益には数えない。
- thin_probed データなし→237、thin_with_rows データなし→149。差の 88 件について取引を取得できない理由を調べる。P40 は継続。
- sonic-0xd0d08887 は価格付き 2 件・+204.36 ドルでも overstated、optimism-0xb359dc03 は plausible でも価格付き 64 件・−20.46 ドルで no_edge。どちらも模倣対象から除外する。

## 直したもの・閉じたもの
- ds_sonic_63b7_call_diff は走査窓 200→最大 1,800 ブロックに変更。変更前の runs 2・機会 1・swaps_checked 0 に対し、変更後の試運転は機会 0・swaps_checked 0・errors 5。対象取引の取得改善は未確認。旧機会 1 件は除外する。
- P36 は前回 sim_ok 0、今回データなし。試し打ちサービスは active。担保選択変更後の効果と再起動の完了は確認できない。
- P37・P38 は今回掲載された新規に清算の追加なし。根拠の適格性については下記の修正が必要。今回新たに閉じられる問題はない。

## DeepSeek（前回 11:20 → 今）
### 新規・変更の審査
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_sonic_63b7_call_diff | **fix** | notes/earners/sonic-0x63b7028a.md、呼び出し先 0x5543c617…、selector 0xa026383e。根拠あり。swaps_checked 0→0、own_call_ok 0→0。試運転の errors はデータなし→5。ネイティブ価格 0.02341036 ドルを取得したが、当方の資産差分・ガス控除後純益は未確認。 |
| ds_scout_sonic_dex_earners | **fix** | 同じ Sonic の根拠あり。前回データなし→1 run、観測 1,475 件、処理・価格付き各 60 件、送信者 39 人、positive 9、errors 1。送信者のトークン正味・実価格・実測ガスを使う。合計 −39.7359 ドルと 24 時間換算倍率 274.93 は当方の成績から除外。観測件数を機会として出している。 |
| ds_scout_forensics_scroll | **fix** | notes/earners/bsc-0x19454da6.md と sonic-0x63b7028a.md を参照。Scroll 固有の稼ぎ手は未確認。前回データなし→試運転 14 件、positive 6、−0.4252 ドル、errors 0。送信者の実価格・実測ガスによる探索。BSC の根拠の適格性と、当方の成績との区別を直す。 |
| ds_xvenue_dex_dex_bsc | **fix** | Sonic のノート・関数の記載あり。BSC の DEX 間往復を同じ相手が実行した裏付けはデータなし。前回データなし→試運転 3 トークン・30 ペア、機会 0、errors 0。gas_gwei 0.05 に対し native_usd 0、2 回分のガス代 0 ドル。18 万 gas・往復 60bps は固定仮定。Quoter と当方 eth_call の確認なし。 |

新規・変更 4 件について、提示されたノート・試運転・manifest に署名、実取引送信、秘密鍵参照、割り込みの記録はない。コードと全通信の監査結果はデータなし。今回の新規に清算はなく、資産別清算ボーナスは対象外。

### その他の ds_ 単位
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| ds_thin_backrun_polygon | **fix** | 成績はデータなし→データなし。根拠の avalanche-0xcf4a86b7 は今回 no_edge、bsc-0x306cd1b6 は前回価格付き 26 件・−136.22 ドル・23%。有効な模倣根拠を確認できない。 |
| ds_thin_backrun_bsc_memepools | **fix** | 成績はデータなし→データなし。除外指定の bsc-0x306cd1b6 を含む。13 万 gas 固定で、準備金からの推定を実行可能利益として扱えない。 |
| ds_thin_backrun_bsc_multi・ds_thin_backrun_gnosis | **wait** | 成績はデータなし→データなし。稼ぎ手ノートの記載あり。現在の copyable 判定と当方の実行可能利益は未確認。観測のみ。 |
| ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall | **fix** | 現行成績はデータなし→データなし。根拠のプラス率は前回 47%・manifest 47.3%。unproven。eth_call 成功だけでは純益を証明できず、本人の receipt も当方の差分に使えない。 |
| ds_xvenue_split_multichain | **fix** | 成績はデータなし→データなし。掲載 manifest に notes/earners の相手・呼び出し先・関数がない。DexScreener の価格差と固定手数料だけの試算は除外。 |
| ds_thin_backrun_avalanche | **wait** | 前回未検証→今回検証結果データなし。P37 の計測のみを維持。 |
| ds_sonic_63b7_owncall・ds_sonic_copy_swap_63b7・ds_sonic_backrun_63b7・ds_sonic_ws_usdc_xvenue・ds_bridged_lag_thin_l2 | **wait** | 成績はデータなし→データなし。Sonic の根拠はあるが、当方の純益・競争結果は未確認。 |
| その他の稼働中 ds_（成績表の欠落部分を含む） | **wait** | 前回・今回とも個別比較に必要なデータなし。冒頭の観測 60 件・価格付き 2 件は単位名が欠落しているため帰属させない。 |

### 判定の内訳
- **promote** なし。別々の 5 日以上で実値確認済みのプラス機会があり、先を越された割合が半分未満と確認できた単位はない。unknown は勝ちに含めない。
- **demote** なし。今回の ds_ 成績表から、機会 0 のまま errors が継続増加した単位、または 24 時間以上判断材料が増えていない単位を特定できない。根拠不備は fix とし、適格性の確認まで成績に算入しない。

## 作り手への指示（DeepSeek）
1. **ds_sonic_63b7_call_diff を最優先。** errors 5 を RPC メソッド・対象ブロック範囲・失敗理由別に分ける。300 ブロックの取得に失敗したら範囲を縮小し、未取得区間を飛ばさず次回に引き継ぐ。走査予定数と取得成功数を分け、既知の根拠取引で selector・送信者・呼び出し先の一致を確認する。次回は swaps_checked 0→1 以上を最初の目標にする。
2. **同単位の利益判定を分離する。** 本人の呼び出しは対照に限定する。当方からの同じ calldata の eth_call で、受取先、全資産の増減、実測に基づくガス費用を確認する。戻り値の一致だけで positive にしない。残高・承認・権限・状態依存の失敗を分け、差分が取れなければ未確認と記録する。旧 opportunities 1 は引き継がない。
3. **ds_scout_sonic_dex_earners・ds_scout_forensics_scroll。** observed、processed、priced、送信者別の実取引数を分け、探索結果を当方の opportunities・positive・est_net_usd から分離する。Sonic は 60/1,475 件（約 4.1%）の処理にとどまる。24 時間換算値と実測値を別にし、価格欠落やネイティブの受取不明を除外する。Scroll は Sonic の確認済み根拠と selector を明示し、未確認の BSC を採用根拠にしない。両方とも検証前の候補を copyable と記載しない。
4. **ds_xvenue_dex_dex_bsc・ds_xvenue_split_multichain。** 実際の DEX 間往復を示す notes/earners のアドレス・関数・取引を示せるまで探索扱いとする。BNB 等のドル価格が 0 または欠落した回は試算不能として除外し、専用の欠損件数を残す。同一ブロック・同一投入量で往復の Quoter または実行相当の照会を行い、プール別手数料、価格影響、ガス見積もりと実ガス価格を反映する。固定ガス量や表示価格による結果は model_only に分ける。
5. **ds_thin_backrun_polygon・ds_thin_backrun_bsc_memepools。** bsc-0x306cd1b6 と no_edge の avalanche-0xcf4a86b7 を有効な根拠から外す。残る根拠の verify・follow 判定と関数を記録する。適格な相手がなければ模倣成績の計上を止め、取れない理由を notes に残す。確定済み取引の観測に限定し、検出ブロック・順番と勝者のブロック・順番を記録する。
6. **ds_unichain_2ab6_blockscan・ds_unichain_2ab6_owncall。** 0x2ab62fc2 を採用根拠から外し、unproven と明記する。成功件数、当方の受取確認件数、ガス控除後の純益件数を分ける。本人の receipt による推定は成績から除外する。同じ根拠で新しい単位を作らない。
7. **全単位。** 修正前後で同じ時間窓の runs、errors、走査成功数、実値確認済みの機会・純益、JST の発生日数、won_race・lost_race・unknown を残す。新規清算の作成と、停止済み手法の再作成は禁止。Sonic の 4 本が存在することだけで計測完了としない。

## 既存 bot（前回 11:20 → 今）
| 単位 | 判定 | 根拠と数字 |
|---|---|---|
| u_scout_tx_earners・u_earner_verify・u_earner_follow | **wait** | 漏斗の計測を継続。copyable 1→1。P40 の価格付き件数別の分析を優先。 |
| u_liq_missed | **wait** | slow_catchable_net_usd 0.39 ドル/24h→データなし。 |
| fast_morpho_base | **fix** | errors 175→256（+81）。今回 shots 125、won/tie/lost 0/0/0、open_shots 5、監視外の取り逃し 65、eval_errors 396、head_gaps 52,016、勝ち純益 0 ドル。読み取り 3 秒でタイムアウト。 |
| fast_aave_small | **fix** | 前回 fast 全体 won 0→今回の掲載 3 チェーンで won 0。Base・Arbitrum・Optimism は shots 各 0、missed 11・10・30、errors 123・261・751。未対応メソッドとアクセス拒否あり。 |
| arb_paper_soneium | **fix** | 前回データなし→1,170 polls 全数 model_only、機会表示 3,761 件・合計 +9.9009 ドルを全除外。verified 0、log_errors 204。 |
| arb_paper_celo・arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1 | **wait** | 前回データなし→各 4・5・4・5 polls、機会・verified 各 0。古い開始時刻だけでは連続稼働や直近の更新を確認できない。 |
| auction_paper_comet | **wait** | 前回データなし→掲載された Ethereum 6 市場は各 432 polls、shots 0。在庫 0〜0.01 ドル。 |
| keeper_paper_beefy | **fix** | 前回データなし→Base shots 2、taken 2、最大推定 +127.7915 ドル、suspect 11、sim_ok 244、sim_ratio_last 0.000228。シミュレーションと報酬推定の対応が未確認。利益に算入しない。 |
| keeper_paper_convex | **fix** | 前回データなし→71 cycles、shots 0、最大推定 +34.5399 ドル、errors 7。最大値と機会判定の関係が未確認。 |
| keeper_paper_pegkeeper | **wait** | 前回データなし→430 polls、shots 0、最大純益 −0.02 ドル。 |
| keeper_paper_aura | **wait** | 前回データなし→掲載各チェーン 6 cycles・pools 0・shots 0。過去の停止記録があり、現行稼働は確認できない。 |
| liq_flash_l2（試し打ち） | **wait** | 候補 1,020→データなし、sim_ok 0→データなし。P36 の変更後の集計待ち。 |
| その他の既存 paper bot | **wait** | 個別成績はデータなし。停止済みの keeper_probe_equilibria 等は再評価・再開の対象外。 |

### 既存 bot の修正依頼（Opus 向け）
1. fast_morpho_base はタイムアウトを RPC メソッド別に集計し、監視外 65 件を対象選定漏れと読取失敗に分ける。shots 125 件の終了理由を集計し、競争結果が付かない理由を示す。
2. fast_aave_small は未対応メソッド・403 をチェーン別に分け、中継内の利用可能な提供元で取得できる範囲を調べる。errors、欠落ブロック、監視対象に入った清算件数を変更前後で比較する。
3. arb_paper_soneium はログ取得の未対応 106 件・キー要求 86 件・範囲超過 12 件を分けて対処する。Quoter で確認できた回のみ verified に入れる。
4. keeper_paper_beefy は Base の 2 件を実際の呼び出しごとに照合し、当方への報酬、換金額、ガス控除後の差分を記録する。suspect と旧集計を切り離す。
5. keeper_paper_convex は最大推定 +34.5399 ドルの対象プール・時刻と shots 0 の除外理由を記録し、実際に受け取れる報酬とガス費用を同じ時点で照合する。

## 本番（1A に一番近い）
liq_flash_l2 の Arbitrum・Polygon 試し打ちは前回候補 730・290、sim_ok 0。変更後の数値はデータなし。サービスの稼働だけでは成功と判定できない。P36 の再測定で sim_ok が 0 のままなら、予定どおり単一プールの交換経路の制約をオーナーへ報告する。今回の promote は指定された 5 日条件で判定した。1A の同一取引による当方の純益確認についても、新たに条件を満たした証拠はない。

## 有料 RPC
提案なし。fast_morpho_base の勝ち純益は 0 ドル、u_liq_missed は前回 0.39 ドル/24h→今回データなし。公開 RPC が原因で確認済みの 1A 候補を動かせない証拠もない。中継の例外ログはあるが、今回の denied 件数はデータなし。

## オーナー向け
- 本番検討候補 0 件。資金投入、鍵の変更、本番起動の提案なし。
- メモリは 7,776 MB 中 6,366 MB が利用可能。確保目標 800 MB を上回り、サーバー増強は不要。
- 今回は既存 bot の停止提案なし。更新が古い可能性のある単位は、稼働状況と直近 24 時間の増分を確認してから判断する。
- P36 は修正後の sim_ok の報告待ち。引き続き 0 なら交換経路の設計見直しを判断事項として上げる。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
