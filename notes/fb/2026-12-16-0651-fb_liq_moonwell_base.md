# fb_liq_moonwell_base（Fable、12-16 06:51 JST、新しい paper の単位）


## 要点（2026-12-18 整理役がまとめた。下の本文・履歴は消していない）
- 何：Base の Moonwell（Compound v2 型）の清算を、フラッシュローン＋清算＋換金の 1 取引で取れるかを eth_call で試算する paper の単位。
- 12-16 07:30：市場がほぼ動いておらず（直近 1,500 ブロックでイベント 0）、まねた相手 0xb28ffbd2 の「24h 1,296 回」は今の Moonwell ではない疑い → 間隔 900 秒に落とした。
- 12-16 19:35：イベント起点の探索で Base の Compound v2 系に清算が見つかり、paper を再開（Opus）。
- 本番：live/ai_reviewed.json に載っており、12-17 00:00 のオーナー指示で paper のプラスを待たずにデプロイしてよい単位。

| 時刻（JST） | 出来事 | 次に見る数 |
|---|---|---|
| 12-16 07:00 | eth_getLogs が 10 アドレス上限で断られ借り手 0 → 10 個ずつに分けた | borrowers |
| 12-16 07:16 | 公開ノードが空の [] を返す → 中継で別の提供元に確かめ直す | empty_logs_caught |
| 12-16 07:30 | アドレスは正しいが市場がほぼ動かない（TVL 412 万ドル） | shortfall_accounts（24h で 0 なら止める） |
| 12-16 19:35 | Compound v2 系の清算を 24h 58 件見つけ再開 | sim_positive_step |

オーナー指示（12-16 06:34）：「Fable で bot を 1 体作ってみて」。実資金なし・送信なし・鍵なし。

## 仮説
Base の Moonwell（Compound v2 型）には、5 分おきに見るだけでも、フラッシュローン＋清算＋換金を 1 取引にしてガス後プラスになる清算が残る。
本番用の bot は Aave v3 型（liq_flash_l2）と Morpho Blue（liq_morpho_base）だけで、Compound v2 型は誰も試算していない。

## なぜこれを選んだか（数字。出典は wiki status 12-16 06:30 と notes/earners）
- 本番の上限表で送れるチェーンは base・arbitrum・polygon。そのうち Aave v3（3 チェーン）と Morpho Base は本番用 bot が見ている。
- 残りで「実際に清算している相手」の記録があるのは Base の Compound v2 型だけ：
  - 0xb28ffbd27f6284005c37c86d5c8a852dc69a3968（呼び出し先 0xfd68f92b45b633bbe0f475294c1a86aecd62985a）：直近 24 時間 1296 回・推定利益 82.4313 ドル・
    平均ガス代 0.05302 ドル（notes/earners/base-0xb28ffbd2.md、ds_scout_leftover_cfork の 12-15 08:10 の自動記録）。証拠の取引 0xa3972d05…21d5。
  - 同じ scout の Base の清算人：0x7094b06e（22 回・−11.898 ドル）、0x075a5571（43 回・−0.5126 ドル）、0xb6af8c9a（43 回・−7.2561 ドル）。
    ＝ プラスなのは 4 人中 1 人。小口を数多く拾う相手で、1 回あたりは 82.4313 ÷ 1296 ＝ 約 0.064 ドル。
  - Moonwell：2026 年 9 月の Base で 213 回・清算者 41・1 位 15%（notes/earners/base-0x704f3fb1.md、Dune 8816397 ほか）。
- 市場の表（u_liq_missed の 24 時間）の「狙う」3 市場（spark_ethereum・aave_scroll・aave_optimism）は上限表の外のチェーンで、カードと型（liq_aave_fork）で既に足されている。
  表は Aave・Morpho の 14 市場だけで、Compound v2 型は載っていない（12-16 06:45 の懸念 3）。

## 弱いところ（正直に）
- 0xb28ffbd2 の u_earner_verify の判定は **thin**（裏付けが薄い）。1296 回は scout が窓の実測を 24 時間に引き伸ばした値で、推定利益は receipt の ERC20 純増 × 価格。
  本物と確かめた稼ぎ手（plausible）ではない。
- 12-14 の Opus の結論は「Moonwell は取れない（規模が小さく、急落時は奪い合い）」。その後 12-15 に「清算を禁止しない・わずかでも拾い切る」の指示があり、
  今回は「取れるか」を推定ではなく同じ取引の試算で測るために作った。
- このクラウドの作業場からはチェーンを読めなかった（中継に届かない。公開 RPC への接続は安全の確認で止められた）。次は未確認で、サーバーの最初の回で確かめる：
  - Comptroller 0xfBb21d0380beE3312B33c4353c8936a0F13EF26C（違えば fail_kind に market_config_bad）。
  - 0xfd68f92b…（まねた相手の契約）が Moonwell の市場を清算していること（earner_seen が増えるか）。
  - 証拠の呼び出し先 0xedc817a2…・0x73902f61… が市場の一覧にあること（evidence_markets_match）。
  - Moonwell の mWETH は redeem でネイティブが届くという前提（契約は届いたネイティブを WETH に包む。違っても動く）。
  - Morpho Blue の flashLoan に借入の資産の残高があること（無ければ Aave v3 の flashLoanSimple に切り替える）。

## 測定方法（何を eth_call で試算するか）
1. Comptroller.getAllMarkets() → 各 mToken の comptroller()・underlying() を確かめる。
2. Borrow・LiquidateBorrow のログで借り手を集める（新しい側は毎回最大 1 万ブロック、古い側は毎回 8,000 ブロックずつ約 30 日前まで）。
3. getAccountLiquidity で shortfall > 0 の借り手 → 借入が最大の市場・担保が最大の市場、返済は closeFactor まで（全部・半分・2 割の 3 通り）。
4. **CForkLiquidator.liquidate(src, mDebt, mColl, borrower, repay, route, minProfit)**（bots/fb_liq_moonwell_base/contracts/src/CForkLiquidator.sol、未デプロイ）を、
   実行後バイトコードを state override で仮のアドレスに置いて eth_call。中身は
   「Morpho Blue の flashLoan（だめなら Aave v3 の flashLoanSimple）→ mDebt.liquidateBorrow → mColl.redeem → プール直（Uniswap v3・Aerodrome の 4 種類、最大 3 段）で換金 → 返す」。
   戻り値（借入の資産の増分）を Moonwell のオラクル価格でドルにし、ガス代（同じ override での eth_estimateGas × eth_gasPrice ＋ L1 の分 0.02 ドル）を引く。
5. ガス後プラス → sim_positive_step（同じ借り手の同じ機会は 1 回だけ。清算されるか健全に戻るまで数え直さない）。est_net_usd に入るのはこれだけ（片側の見積もりは入れない）。
6. 他人の清算と見比べる：先にプラスを見ていた → won_race、借り手は知っていたがプラスを見ていなかった → lost_race（fail_kind の race_lost）、知らない借り手 → unknown。
- 契約のスワップと安全の作りは MorphoLiquidator v2（liq_morpho_base）を写した。清算の入口（借りる・liquidateBorrow・redeem）だけが新しい。
  1 回の最大損失の保証は atomic_revert（利益不足・換金不足・清算の失敗はリバート、呼べるのは owner だけ）。割り込み（サンドイッチ・フロントラン）はしない。

## 前後で比べる指標
| 指標 | 前（12-16 06:30） | 後（次の wiki で見る） |
|---|---|---|
| Compound v2 型を自分で試算する単位 | 0 | 1 |
| positive_verified（この単位） | — | 1 以上なら live-release 1A の候補 |
| fail_by_kind の内訳 | — | sim_revert_swap / sim_revert_route / sim_revert_protocol / sim_negative / race_lost / dust_skipped |
| race_cum の won_race ÷（won_race＋lost_race） | — | 5 分おきで間に合う割合 |
| paper 全体の「同じ取引の試算プラス」の単位 | 0 / 16 | 1 以上になるか |

## テスト（このクラウドの作業場）
- tests/test_fb_liq_moonwell_base.py：17 件すべて通る。rpc をにせチェーンに差し替えた step（必須の欄・利益の計算・calldata・理由コード・数え直さないこと・won/lost_race）と、
  anvil に Compound v2 型のまね（contracts/test/Mocks.sol）を置いて埋め込んだバイトコードそのものを試算するテスト
  （返済 44.955 → 担保 49.4505 → 利益 4.4955 がぴったり、Morpho が空なら Aave へ、ネイティブで届いた担保を包む、minProfit 未満はリバート、owner 以外は呼べない）。
- agents_ds/builder.py の check_code：問題 0。
- python -m pytest -q tests：127 件すべて通る（main の 1cc9459 に載せ直した後）。

## 結論
まだ無い（サーバーで動いてから）。anvil のまねでプラスが出ることは、実際の Moonwell でプラスが出ることの証拠ではない。

## 履歴（日付つきの追記、古い順）

### 12-16 07:00 サーバーでの初回（オーナーが qdbot で 1 回実行）
- 前提の確認：Comptroller 0xfBb2…F26C は正しかった（markets 21・markets_skipped 0）。証拠の取引の市場は 2 つとも Moonwell の市場と一致（evidence_markets_match：mUSDC 0xedc8…6c22 ほか）。
- 失敗：eth_getLogs が「A maximum of 10 addresses is allowed」（allnodes）で 2 回とも断られ、借り手 0。
- 直し：単位は市場のアドレスを 10 個ずつに分けて読む（ADDR_PER_CALL）。中継もこの文言を別の提供元へ回す。テスト追加。
- 次に見る数：borrowers（0 → 増える）、shortfall_accounts、third_party_liqs・earner_seen、sim_positive_step。

### 12-16 07:16 オーナーの切り分け（中継経由の eth_getLogs、Moonwell の mUSDC・mWETH、直近 1,500 ブロック）
- 全イベント・Borrow だけ・Borrow と清算 の 3 通りとも n=0、エラーなし。→ イベントの形ではなく、中継の先の一部の公開ノードがログを出さず空の [] を返している（P54 と同じ症状）。
- 直し（中継）：50 ブロック以上の空の答えは、その提供元に 1 時間以内の「中身のある答え」の実績が無ければ別の提供元で 1 回確かめる。別の提供元が中身を返したら最初の提供元の eth_getLogs を 1 時間外す（relay_stats の empty_logs_caught で数える）。テスト 2 件。
- 次：中継の再起動後（qd-sync が rpc_relay.py の変更で再起動）に同じ 3 行の確認で n>0、単位の borrowers>0。

### 12-16 07:30 3 つの確認（オーナーがサーバーで実行）
1. アドレス：正しい（Comptroller から 21 市場、証拠の取引の市場と一致。Dune 8816439 の 9 月の清算の市場とも一致）。
2. まねた相手の清算：見えない。中継は正常（Base の USDC は直近 20 ブロックで 148 件のログ）なのに、Moonwell の市場は直近 1,500 ブロックで全イベント 0 件、単位も約 2.2 万ブロックで Borrow・清算 0 件。
   原因：Moonwell Lending の TVL は 2024-12 の 2.36 億ドルから 2026-12-10 に 412 万ドルへ縮小（DefiLlama。2026-08-27 に 870 万ドルの事件）。市場がほぼ動いていない。
   → まねた相手 0xb28ffbd2 の「24h 1,296 回」は今の Moonwell ではない（scout の数字の取り違えの疑い）。
3. 試算：借り手が 0 人なので試算まで届かない（sim_positive_step 0）。
### 判断
- 間隔を 300→900 秒にして、30 日分のさかのぼり（約 2 日）で取り残しの借り手（不良債権以外）が見つかるかだけ見る。24 時間で shortfall_accounts 0 なら止める。
- 教訓：カードの前に、市場が生きているか（TVL・直近のイベントの数）を確かめる。wiki_digest の市場の表は u_liq_missed の実測なので、この確認を通っている。Fable には実測の無い市場を選ばせない。

### 12-16 19:35 再開（Opus）
- 止めた理由（市場がほぼ動いていない）は、07:30 の時点の観測。直したイベント起点の探索で、Base の Compound v2 系（Moonwell の mToken）に
  24 時間で 0xfd68f9… 40 件（清算者 2）・0xedc817…（mUSDC）10 件（清算者 7）・0xb864ba… 8 件（清算者 1）が見つかった。
- オーナー指示「あいかわさんと全く同じに」：競争相手の少ない市場を数で拾う。チェーンの絞り込みも外れた。→ paper を再開して試算まで届くかを測る。
