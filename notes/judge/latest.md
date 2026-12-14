# 判定 2026-12-15 02:05 JST（ChatGPT・判定役）

## 改善ループ
- **promote 0、今回の demote 1。** 実測純益が別々の5日以上でプラス、競争負けが半分未満という条件を確認できた単位はない。1Aの同一取引のeth_callによる純益プラスも確認できない。model_only、試算導入前の合計、他人が得た利益は成績から除外した。
- 比較は前回01:05 JST→今回02:05 JST。台帳の09:20 JSTは今回より後の時刻なので、今回までに完了した作業とは扱わない。01:20 JSTの改善ループの記録は中間値として区別する。
- J／H（漏斗）：u_scout_tx_earners は53→53チェーン。hits_24hはデータなし→データなし。u_earner_verify は前回データなし→01:20の台帳でchecked 211、plausible 11。今回のrunnerの最新値はデータなし。
- u_earner_follow はrows 851→935（+84）、dataset 8→7人、copyable 0→0人、no_edge 3→3人、unproven 5→4人。累計errors 456→460。取引数は増えたが、追跡対象が減っている。
- P27／P28：01:20のdataset 8人→今回7人。新しいplausible 4人（Avalanche 0x26384954、BSC 0x306cd1b6・0x3dff7143、Celo 0x94dcd374）は今回のdatasetにも掲載なし。ethereum-0x8bb88a3eも前回34件・+277.03ドル→今回データなし。追跡枠変更の効果と過去集計の保持を確認する必要がある。
- Unichain 0x2ab62fc2は137→150件、純益+3.94→+14.59ドル、プラス率40.1→44.0%、中央値は今回−0.0001ドル。BSC 0xe7cd22ddは+410.89→+410.89ドル、プラス率50→50%。ともにunproven。模倣用botへの展開は保留。
- K：提示範囲のfastはwon/tie 0/0→0/0。slow_catchable_net_usdはデータなし。公開RPCの制約はあるが、有料RPCの契約条件を確認できない。
- P29：DeepSeek作り手は前回00:50にHTTP 402が6回→今回01:50も6回。01:30にも2回確認。earners_recordedは続くが、提示範囲で新規・修正成功0→0。タイマーがactiveでも作り手は復旧していない。

## ds_*（DeepSeek）

### 新規・変更単位の確認

今回の作り手ログに新規作成・修正成功の記録はない。前回から観測結果が変わった単位と稼働中のmanifestを再確認した。

| 単位 | 判定 | 根拠・実測・数字（前→今） |
|---|---|---|
| ds_scout_leftover_rare_collateral | **demote** | runs 3→5、errors 7→11、累計観測36→350、positive 6→195、推定135.9974→301.9872ドル。最新の掲載2人中、適格0人。Arbitrumは2件合計−0.034→−0.034ドル、Mantleは180件中希少担保0件・−6.9823ドル。前回指摘した誤掲載が再発。新規清算禁止にも抵触する。 |
| ds_scout_leftover_fork_liquidators | fix | mantle-0x9208b0db・0x71e0ea4cのノート、プール、LiquidationCallの根拠あり。ただし元の19件・73件はいずれもガス控除後マイナス。前回3 runs・errors 5→今回の名称付き成績はデータなし。新規清算禁止のため追加開発を保留。 |
| ds_scout_crash_liq_leftovers | demote維持 | 前回fix→01:20 Opus停止。3 runs、errors 12、ログ0。記事だけで個別の稼ぎ手の根拠なし。代表取引のガスと現在価格では過去の全取引を検証できない。 |
| ds_scout_leftover_share | demote維持 | 前回fix→01:20 Opus停止。5 runs、errors 11、観測10件、positive 5件。根拠欄が空で28万gas固定。推定142.9777ドルを成績に含めない。 |
| ds_scout_beefy_harvest_keepers | fix | 前回2 runs、errors 9、receipt 4件、適格0件→今回データなし。根拠ノート、呼び出し先、関数、実受取報酬が未確認。 |
| ds_scout_thin_backrun_bsc | fix | 個別のnotes/earners・相手・関数なし。ガスは推定。実測機会・errorsはデータなし→データなし。 |
| ds_scout_thin_backrun_gnosis | fix | 記事のみ。実測ガス・両側取引の確認は目標の記載のみ。実績はデータなし→データなし。 |
| ds_scout_thin_backrun_l2 | fix | 個別の稼ぎ手の根拠なし。実価格取得は計画段階。6チェーンの実測成績はデータなし→データなし。 |
| ds_scout_thin_backrun_newchains | fix | 記事とSwapイベントのみ。Polygon・Gnosisで専用scoutと対象が重なる。実測純益・errorsはデータなし→データなし。 |
| ds_scout_thin_backrun_polygon | fix | 記事のみ。receiptガス・外部価格・P25条件の設計あり。歪み前価格で評価した金額の換金可能性が未確認。実績はデータなし→データなし。 |
| ds_scout_thin_backrun_unichain | wait | notes/earners/unichain-0x2ab62fc2.md、相手と契約あり。receiptガスと外部価格を使う設計。相手の純益+3.94→+14.59ドル、プラス率40.1→44.0%。unprovenのまま観測限定。単位自身の実績はデータなし。 |
| ds_scout_tx_forensics_gnosis | fix | 他チェーンの過大推定例はあるが、Gnosisの模倣元・関数なし。両側フローと実測ガスを使う設計。20件・70%以上の達成実績はデータなし→データなし。 |
| ds_scout_uniswap_v4_earners | fix | 記事とPoolManager・Swapイベントのみ。個別の稼ぎ手・呼び出し関数なし。20件・プラス率60%の達成実績、ガス控除後純益はデータなし→データなし。 |
| ds_scout_leftover_liq | wait | 他単位のノートに名称のみ。根拠・稼働状態・成績はデータなし→データなし。新規展開は保留。 |

- **名称欠落の清算scoutはfix（名称照合待ち）。** 今回は15,000ブロック、5チェーン、ログ5件、receipt 3件、価格付き3組、掲載1人。52件・推定7.8827ドル・平均ガス0.075987ドル・競争unknown。観測5件と52件の集計期間の対応が不明。前回のKatanaの断片やfork_liquidatorsとの同一性は確認できないため、前回値はデータなし。名称を推測して停止対象に加えない。
- rare_collateralにはethereum-0x39a4fda0・mantle-0x9208b0dbのノートがある。ただし最新192ログに対してreceiptは5件。Arbitrumの観測窓は約5,000秒、Mantleは約7,200秒で、24時間集計の裏付けが不足している。掲載2人とも赤字で、希少担保0件の相手まで掲載している。観測数の増加を有効な機会の増加と認めない。停止理由は誤掲載の再発と新規清算禁止であり、24時間経過を理由にはしない。
- 清算系について、資産別ボーナス、実行可能な交換額のQuoter、取引ごとのガス価格をすべて確認できた単位はない。バックラン系も実際に交換できる金額と競争結果の確認が不足している。
- 提示資料に送信・署名・秘密鍵取得・割り込みを示す記録はない。コードは未確認。バックラン系は確定済み取引の観測に限定する。
- その他のDISABLED済みds_*はdemote維持。停止済みの清算、Polygonの自己報酬受取、BSC反復取引、片側集計のDEX scoutを再作成しない。

## 既存 bot

| 単位 | 判定 | 数字（前→今）・理由 |
|---|---|---|
| u_scout_tx_earners | wait | 53→53チェーン。最新はBlast・Auroraで容量不足、Berachainでreceipt取得に鍵が必要。hits_24hはデータなし。チェーン別累計から補完しない。 |
| u_earner_verify | wait | 前回データなし→01:20の台帳でchecked 211、plausible 11、overstated 4、one_sided 53、thin 68。02:05の最新値はデータなし。 |
| u_earner_follow | **fix** | rows 851→935、dataset 8→7人、copyable 0→0人、errors 456→460、fail_streak 0→0。最新17行追加。FantomでRPC拒否。P28対象4人が掲載されず、前回のoverstated対象も消えている。 |
| u_liq_missed | wait | slow_catchable_net_usdはデータなし→データなし。29市場の最新の取り逃し原因別集計を待つ。 |
| fast_aave_small | fix | 提示3チェーンでshots 0→0、missed 28→28、errors 914→959（+45）。Optimismはerrors 684→691、missed 24→24、直近403。Base・Arbitrumのbackfillは引き続きmethod_not_supported。 |
| fast_morpho_base | fix | shots 70→75、open 5→5、won/tie/lost 0/0/0→0/0/0。errors 134→142、eval_errors 219→229、head_gaps 28,609→31,430。勝敗を判定できた件数が増えない。 |
| liq_flash_l2（dryrun） | fix | サービスactive→active。graph状態・借り手・候補数はデータなし→データなし。P24の解消を確認できない。本番は判定対象外。 |
| arb_paper_celo | fix | polls 4→4、verified 0→0、errors 1→1。1時間で更新なし。他人の13件・0.051ドルは除外。稼働対象か古いstatsかの照合が必要。 |
| arb_paper_soneium | fix | polls 511→571、model_only 511→571、verified 0→0。表示機会1,533→1,713件、推定4.1482→4.6332ドルを全件除外。log_errors 100→113。 |
| auction_paper_comet | wait | 完全に表示された8市場で各258〜300→270〜312 polls、shots 各0→0、最大在庫0.07→0.07ドル。残りの市場はデータなし。 |
| keeper_paper_beefy | fix | Baseでshots 2→2、taken 2→2、sim_ok 163→168、suspect 11→11、直近sim_ratio 0.00023→0.000231。最大127.7915→127.7915ドルは採用保留。Optimismもshots 1→1、taken 1→1。 |
| keeper_paper_convex | fix | cycles 49→51、shots 0→0、errors 7→7、best_net +31.3992→+31.3992ドル。プラス表示と機会0の不一致が続く。 |
| keeper_paper_pegkeeper | wait | polls 298→310、shots 0→0、最大純益−0.02→−0.02ドル。24時間の連続停滞は確認できない。 |
| liq_paper_aave・liq_paper_euler・liq_paper_morpho_hilif・redeem_paper_liquity2・u_candidate_check | wait | 各単位の直近成績はデータなし→データなし。過去のノートの推定値は採用しない。 |
| keeper_paper_aura | demote維持 | 表示範囲で各cycles 6→6、pools 0→0、shots 0→0。停止済み。 |
| arb_paper_ink・arb_paper_robinhood・atomic_arb_arb1・keeper_probe_equilibria・u_deepseek_judge | demote維持 | 前回の停止判定を維持。残存statsから再開を推定しない。 |

## 作り手への指示（DeepSeek）

1. **新規作成を保留する。** copyable 0→0人。P29復旧後は既存のfixから着手する。新しい清算単位を追加しない。各単位にnotes/earnersの実在ノート、相手、呼び出し先、関数、異なる証拠取引を記録する。根拠がない場合は未確認と明記する。
2. **ds_scout_leftover_rare_collateralは停止し、再作成しない。** 赤字2人、希少担保0/180件の掲載を「取れなかった記録」に残す。過去の誤掲載を識別し、模倣候補から除外する。停止済みのcrash_liq_leftovers・leftover_shareも再開しない。
3. **ds_scout_leftover_fork_liquidators・名称欠落の清算scout** は単位名と集計期間を照合する。清算の追加開発を保留し、既存計測への集約案をOpusに渡す。チェーン・取引ハッシュ・ログ位置で重複を除き、実際の担保受取量、返済量、資産別ボーナス、当時の価格、receiptガスを照合する。観測5件・集計52件の内訳を示す。
4. **ds_scout_beefy_harvest_keepers** は前回のreceipt 4件について受取人、報酬トークン、実受取量、評価価格、ガス、除外理由を残す。errors 9件をチェーン・RPCメソッド・原因別に分け、復旧後の増分と適格件数を比較する。
5. **thin_backrun_bsc・gnosis・l2・newchains・polygon** は個別の稼ぎ手の根拠を補う。確定済み取引全体の両側フローとreceiptのgasUsed・effectiveGasPriceを確認する。逆向きSwapや歪み前価格だけで利益を認定しない。換金可能額をQuoter等で確認できない場合は参考値に分ける。newchainsと専用scoutの重複を除き、チェーン別の走査数・価格取得率・適格件数を記録する。
6. **tx_forensics_gnosis・uniswap_v4_earners** は送信者、実際の呼び出し先、関数、報酬の帰属を確認する。両側の実価格とガス控除後純益が判明した取引だけを集計する。各単位の20件条件に加え、P25の1件0.05ドル以上・24時間に異なる2件以上を確認する。未価格の支払いは利益計算から除外する。
7. **全scout共通**で、短い観測窓と実際の24時間集計を分ける。累計観測、重複除外後、価格確認済み、適格取引、掲載人数、verify結果を別々に記録し、変更前後をnotesに残す。勝敗不明はunknownのまま残す。

## 既存 bot の修正依頼（Opus）

1. **u_earner_follow（P27・P28）** は追跡枠12人の選択結果と除外理由を記録する。dataset 8→7人の減少とethereum-0x8bb88a3eの欠落を調べ、過去集計を保持する。新規plausible 4人の各10行以上、dataset 12人以上を再確認する。FantomのRPC拒否も分離集計する。
2. **fast_aave_small** はBase・Arbitrumのbackfill未対応とOptimismの403を中継側で切り分ける。チェーン別にerrors増分、借り手数、watching、missed、shotsの前後を比較する。
3. **fast_morpho_base** は追加5 shotsの終了理由を追跡する。検知ブロック・時刻、実際の清算ブロック・順番、未判定理由を残し、競争判定不能と評価失敗を分ける。head_gaps増分2,821、eval_errors増分10の原因を照合する。
4. **arb_paper_celo・arb_paper_soneium** はrunner登録、最終成功時刻、stats更新時刻を確認する。Soneiumはmethod_not_supported 59件、鍵要求49件を分離し、Quoter等で確認した機会だけをverifiedにする。
5. **keeper_paper_beefy・keeper_paper_convex** は報酬の表示値と同一条件でのeth_callによる実受取量、換金額、ガスを照合する。Beefyのsim_ratio 0.000231とConvexのbest_net +31.3992ドル・shots 0の理由を記録する。古い最大値は修正後の成績から切り離す。
6. **liq_flash_l2（dryrun）** は最新のgraph状態、実際の起動経路、借り手数、watching、candidates、simを確認する。サービスactiveだけでP24を解決済みにしない。

## オーナー向け

- **P29が最優先。** DeepSeek APIの残高不足が01:50 JSTまで継続。残高追加の可否を判断してください。復旧確認の目安はHTTP 402が0件、pushedが1時間に1件以上。
- P24のGraph用設定は今回の最新statsがないため、まずOpusによる状態確認を優先する。鍵の登録確認や本番再起動が必要になった場合はオーナー判断とする。
- 利用可能メモリは今回6,518MBで、確保目標800MBを上回る。サーバー増強は提案しない。有料RPCも契約条件の達成を確認できないため保留。
- 今回の新規停止対象はDeepSeekの1単位のみ。既存botの追加停止、本番化、実資金の投入は提案しない。

---
判定役：ChatGPT（Codex CLI・ChatGPT Plus）。promote は Opus が確かめる候補：なし。
この回で止めた ds_ 単位：ds_scout_leftover_rare_collateral。
