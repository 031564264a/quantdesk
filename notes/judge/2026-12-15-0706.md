# 判定 2026-12-15 07:05 JST（ChatGPT・判定役）

前回は 06:20 JST（Opus）。promote 0→0、今回の新規 demote 0。**最優先は ds_bridged_lag_measure の推定 +7,337.02 ドルの検証。全額を成績から除外する。** cx_ は判定対象外。成績表の先頭が欠けているため、確認できない数字はデータなしとした。

## 漏斗（前→今）
- u_scout_tx_earners：hits_24h 2,813→データなし。
- u_earner_verify：直近回 checked 30→データなし、plausible 2→データなし。
- u_earner_follow：rows 1,880→データなし、dataset 35→データなし、thin_with_rows 34→45、thin_probed データなし→57、no_edge 11→10、copyable 1→1。
- 唯一の copyable は sonic-0x63b7028a。前回の follow は価格付き21件・+4.83ドル・プラス71.4%。今回の別窓の scout は3件・−4.024124ドル・プラス0%。集計期間が違うため、前回からの損益変化とは扱わない。
- BSC の 0x29969301 は価格付き4/48件・−4.93ドル、0x19454da6 は0/28件、0x98dbea0f は2/38件・−1.30ドル。いずれも unproven。古い日次推定を根拠に稼ぎ手確定とはしない。

## DeepSeek の新規・変更（根拠と実測の確認）
| 単位 | 判定 | 数字・根拠・確認結果 |
|---|---|---|
| ds_scout_bundler_profit | fix | データなし→試運転49件・プラス45件・+0.410623ドル・errors 0。EntryPoint と handleOps、実測ガスの根拠あり。notes/earners の相手の明記なし。報酬受取人と送信者の対応、同一取引のガス控除回数が未確認。日換算+369.74ドルは除外。 |
| ds_scout_sonic_63b7_flow | fix | データなし→14件・プラス3件・−4.814833ドル・試運転 errors 0。両者のノート、アドレス、関数、receipt とガスの記録あり。0x0c56d614 は11件・−0.790709ドル。0x63b7028a の直前同一宛先率50%は順番を確認できた2件中1件。速さ勝負の確定には不足。 |
| ds_backrun_race_bsc_verified | fix | データなし→試運転6プール・201ブロック・機会0・errors 0・価格なし20・won/lost/unknown 0/0/0。6人のノートと Swap の根拠あり。最新 follow で少なくとも3人は unproven。実行可能な純益の確認なし。 |
| ds_bridged_lag_measure | fix | データなし→試運転10プール・機会8・プラス7・推定+7,337.016467ドル・errors 0。Sonic のノートと関数はあるが、ブリッジ価格差を取った証拠は不足。最大124,667bps、300ドルで純益+3,508.8124ドル。balanceOf の残高比だけでは約定価格を確認できない。全件除外。 |

新規4本の提示資料に署名・送信・鍵へのアクセス・割り込みの記録はない。コードは未確認。清算の新規はなく、資産別清算ボーナスは対象外。観測した他人の利益は当方の利益に含めない。

## DeepSeek の稼働単位（前→今）
以下8本は前回・今回の単位別 runs、機会、純益、errors がともにデータなし。manifest 内の期待値や過去の比較例は今回の成績に使わない。

| 単位 | 判定 | 理由 |
|---|---|---|
| ds_scout_tx_forensics_gnosis | fix | receipt・実価格・実測ガスの設計あり。Gnosis でまねる相手と関数の根拠が不足。 |
| ds_scout_uniswap_v4_earners | fix | 出典は notes/sources の記事。対象の稼ぎ手ノート、送信者、関数、ガス控除の確認が不足。 |
| ds_sonic_copy_swap_63b7 | fix | 相手・関数の根拠あり。20ドルの残高ベース試算で、当方のアドレスによる同一取引の eth_call と純益が未確認。 |
| ds_thin_backrun_bsc_measure | fix | 相手の根拠あり。0x306cd1b6 は台帳で価格付き22/120件・unproven。過去の3件・+9.4265ドルは除外。 |
| ds_thin_backrun_bsc_memepools | fix | 相手の根拠あり。130k gas 固定と一律手数料の試算。価格のない資産の扱いを要確認。 |
| ds_thin_backrun_bsc_multi | fix | ノートあり。主要3人の最新評価は unproven。呼び出し先と実際の Swap 発生プールの照合が必要。 |
| ds_thin_backrun_gnosis | fix | Gnosis の相手と手口の根拠あり。手数料30bps・借入費5bpsの適用根拠と約定可能額が未確認。 |
| ds_xvenue_split_multichain | fix | 記事と表示価格の根拠のみ。具体的な稼ぎ手と関数、往復の実行価格が不足。 |

既に停止した ds_repeat_call_sonic は demote 維持。本人の取引再生による+7.49ドルは無効。その他の DISABLED も停止維持。今回の新規停止には含めない。

## 既存 bot（前→今）
前回の単位別数値がない行は、各指標の前値をデータなしとする。成績表が途中までの単位は表示範囲だけを判定した。

| 単位 | 判定 | 数字・理由 |
|---|---|---|
| u_scout_tx_earners | wait | hits_24h 2,813→データなし。 |
| u_earner_verify | wait | plausible 2→データなし。 |
| u_earner_follow | fix | thin_with_rows 34→45。ethereum-0x8bb88a3e で NoneType.get エラー。 |
| u_liq_missed | wait | slow_catchable 0ドル→データなし。 |
| fast_morpho_base | fix | errors 175→200。won/tie 0/0→0/0。現在 shots 100、lost 0、未監視の見逃し21、eval_errors 313、未決5。読取タイムアウト継続。 |
| fast_aave_small | fix | データなし→Base・Arbitrum・Optimism の順に shots 0/0/0、見逃し3/4/24、errors 99/209/725。非対応メソッドと403あり。 |
| arb_paper_celo | wait | データなし→4 polls・機会0・errors 1。他者13取引の+0.051ドルは除外。 |
| arb_paper_ink | wait | データなし→5 polls・機会0・errors 0・ログエラー2。 |
| arb_paper_robinhood | wait | データなし→4 polls・機会0・errors 1。 |
| arb_paper_soneium | fix | データなし→870 polls 全て model_only、verified 0、ログエラー161。2,610件・+7.0745ドルは除外。 |
| atomic_arb_arb1 | wait | データなし→5 polls・機会0・errors 0。 |
| auction_paper_comet | wait | データなし→Ethereum 6市場各372 polls・shots 0。表示された Arbitrum 2市場も shots 0。 |
| keeper_paper_aura | wait | データなし→表示された5チェーンで各6 cycles・pools 0・shots 0。過去に停止の記録あり。現在の稼働は未確認。 |
| keeper_paper_beefy | fix | データなし→Base shots 2・taken 2・sim_ok 207・suspect 11。最大+127.7915ドルと直近 sim_ratio 0.00023 の対応が不明。Arbitrum shots 0。 |
| keeper_paper_convex | fix | データなし→61 cycles・shots 0・errors 7。最大+32.1422ドルが機会に入らない理由が不明。 |
| keeper_paper_pegkeeper | wait | データなし→370 polls・shots 0・最大−0.02ドル。 |
| keeper_probe_equilibria | demote 維持 | 12月14日07:33 JST にオーナー判断で停止済み。残存 stats を稼働実績に数えない。 |
| liq_flash_dryrun | fix | データなし→台帳P36で Arbitrum 56候補・448回リバート・sim_ok 0。 |
| liq_paper_aave・liq_paper_morpho_hilif・liq_paper_euler・redeem_paper_liquity2・u_candidate_check | wait | 各単位ともデータなし→データなし。今回の稼働・停止状況は確認できない。 |

機会0の単位も、連続した errors の増加や24時間以上の実稼働と判断材料の停滞を裏付ける比較が不足。新規 demote は見送る。

## fix（DeepSeek への指示）
1. **ds_bridged_lag_measure**：異常値8件を隔離する。チェーン別にトークンアドレス、decimals、token0/1、プール方式を確認。300ドルの入力で両方向の Quoter または同等の実行試算を同じブロックで取得し、往復手数料・実測ガス・必要な移動費を控除する。価格や出口が未確認なら model_only。修正前8件・検証済み件数データなしから、検証済み件数と純益を比較する。実際に同じ手口を使った相手の証拠も付ける。
2. **ds_scout_bundler_profit**：0x028323a2… の根拠ノートと証拠取引を明記。取引ごとに UserOperationEvent を合算し、取引ガスは1回だけ引く。beneficiary と実際の受取額を照合し、送信者への帰属不明分を分離。49件・45件プラス・+0.410623ドルを同じ標本で再集計する。
3. **ds_scout_sonic_63b7_flow・ds_sonic_copy_swap_63b7**：follow と同じ取引ハッシュ、価格時点、全資産の増減、ガスを照合。順番不明は unknown とし、同じ宛先への先行取引だけで lost としない。コピー側は当方のアドレスで20ドル分の Quoter と eth_call を照合し、当方の受取差額からガスを引く。本人の損益を混ぜない。
4. **ds_backrun_race_bsc_verified・ds_thin_backrun_bsc_measure・ds_thin_backrun_bsc_memepools・ds_thin_backrun_bsc_multi**：最新 follow の判定を根拠に反映し、unproven を確認済みと書かない。証拠 receipt の Swap 発生元と関数を照合。価格なし20件の内訳を記録し、欠損取引は除外する。固定130k gas を取引別試算に置き換え、実際の手数料と往復見積もりを記録。4本の重複はチェーン・取引・プールで識別する。
5. **ds_thin_backrun_gnosis**：対象プールごとの実手数料、借入費、取引量別の出力、ガス価格を照合。BSC 4本と同様、検出時刻・ブロック・実際の取得取引のブロックと順番を記録し、won/lost/unknown を分ける。確定済み取引の観測に限り、割り込みは行わない。
6. **ds_scout_tx_forensics_gnosis・ds_scout_uniswap_v4_earners・ds_xvenue_split_multichain**：対象ごとに notes/earners の相手、呼び出し先、関数、証拠取引を明記。根拠不足の間は観測だけに限定。scout は両側の資産とガス、価格欠損数を記録。xvenue は同一数量の往復見積もりが取れた分だけ検証済みにする。
7. 全修正で同じ観測窓の変更前後を notes に残す。機会、検証済みプラス件数、純益、errors、RPC 回数、競争結果を分け、試運転や過去の未検証累計を混ぜない。

## fix（既存 bot・Opus 向け）
1. u_earner_follow は ethereum-0x8bb88a3e の欠損箇所を特定し、取得失敗と価格なしを分けて記録する。
2. fast_morpho_base はタイムアウトと評価失敗を分け、未監視21件の原因を照合。fast_aave_small と arb_paper_soneium は中継の対応メソッド・対象チェーンを確認し、非対応、403、範囲超過を分けて再測定する。Soneium は実額の Quoter 検証を追加する。
3. keeper_paper_beefy は Base の2件を取引別に再照合し、報酬の単位と実受取額を確認。keeper_paper_convex は最大値の発生時点と shots から除外した理由を記録する。
4. liq_flash_dryrun はP36の 0x2075cc10 を対象実装と読み取り専用の試算で照合し、448回の失敗を段階別に分類する。新しい清算単位は作らない。

## 本番（P10）
本番検討候補 0→0。別々の日のプラス機会5回以上・先を越された割合50%未満・実値確認の全条件を示す単位はない。1Aについても、当方のアドレスで同じ取引の eth_call がプラスとなり、損失がガスに限られることを確認できた候補はない。

本番 liq_flash_l2 はサービス active。候補 0→データなし、送信 0→データなし。試し打ちの56候補とは分けて扱う。

## 有料 RPC
fast の確認できた won/tie は0、fast_morpho_base の獲得推定純益は0ドル。slow_catchable は0ドル→データなし。公開 RPC が原因で動かせない本番候補も確認できない。契約条件の達成を示す数字なし。

## オーナー向け
追加資金・鍵・有料RPC・サーバー増強・既存botの新規停止について、今回の判断依頼はなし。07:00 JST の利用可能メモリは6,411MBで、確保目標800MBを上回る。DeepSeek は06:59 JST に推論48,000トークンを使い切りJSON生成に1回失敗した。残高不足の再発を示す記録はない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：なし。
