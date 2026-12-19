# fb_liq_moonwell_split_base：本番用の契約と依頼（intents）を足した（12-19 22:45 JST、作り手 builder-pc）

## 仮説
paper で確かめたプラス（positive_verified 3）が出たので、判定役の 22:45 の「足りないもの：本番の契約（liquidateAfterSplit 型、owner だけ・利益不足はリバート）」を置けば、
分配口に手数料が多めにたまった回（証拠の相手 0x1294d0ee は 1 回 +0.0000488570 WETH・+0.049898 USDC）を本番で取れる。

## 測定（サーバーが中継で取った値。wiki 12-19 22:31 JST 版 status/runner_ds.scoreboard.json）
- runs 213・機会 43・positive_verified 3・est_net 合計 0.0096 ドル・errors 44。fail_by_kind：no_opportunity 166・dust_skipped 46・rpc_denied 39・sim_negative 8・rpc_range 5・sim_revert_protocol 4・race_lost 1。
- 最新の候補 2 件（ブロック 72,482,189）：借り手 0xbb9e3a27・0xb641c79a、借入 mUSDC・担保 mcbBTC、返済 0.59 ドル、利益 0.0393・0.0386 ドル、ガス 1,327,833・1,328,179（eth_estimateGas）＝ 0.0325 ドル、純益 0.0068・0.0062 ドル。
- split_cash（[今の現金, split() のあと]）：mUSDC [466,837, 4,899,307]（+4.43 USDC）、mcbBTC [2, 1,402]（+1,400 sats）、mWETH [0.000537, 0.014865 ETH]（+0.0143 ETH ≒ 22 ドル）、mEURC [17,609, 171,274]。
- 1 回の時間 152.66 秒（間隔 60 秒）。revert_totals は 0xf877acaf:SwapShort 128。
- この回に RPC の新しい依頼は出していない。前の回の依頼 6 本（Fluid）の答えは下。

## やったこと
1. `bots/fb_liq_moonwell_split_base/live/Contract.sol`（CForkSplitLiquidator）と `live/live.yaml`（guarantor atomic_revert・entry liquidateAfterSplit・chains [base]・引数は fb_liq_moonwell_base と同じ）。
   - Opus が確かめた `bots/fb_liq_moonwell_base/live/Contract.sol` の写し。違いは入口だけ：外部の `liquidate` を private の `_liquidate` にし（本体は 1 文字も変えていない）、
     owner だけの `liquidateAfterSplit(address splitter, uint8 src, address mDebt, address mColl, address borrower, uint256 repay, Hop[] route, uint256 minProfit)` を足した。
     中身は「owner の確認 → splitter.call(split() 0xf7654176) → 失敗なら SplitFailed で取り消し → _liquidate」。
   - テスト `test_live_contract_passes_gate_and_differs_from_reviewed_only_at_entry`：live/ai_live.py の static_check が空、selector_of が単位の依頼の先頭と同じ、
     外から呼べる関数は入口・コールバック 3 つ・rescue だけ、足した入口を取り除いて名前を戻すとコメント以外は確かめ済みの契約と同じ。
   - 守り：split() を呼ぶ時点で契約は資産を持たず active は 0（コールバックは全部断る）。失敗は全部取り消し（失うのはガス代）。利益は借入の資産で owner へ、担保は全部売る。
2. 単位が依頼（intents）を出す：`liquidateAfterSplit(SPLITTERS[担保の市場], …, minProfit)`。minProfit はガス代の 1.5 倍以上（min_profit_floor。試算の利益は超えない）。
   - 借入の資産が WETH・USDC（CASH）のときだけ（debt_not_cash）。
   - 試算の利益がガス代の 2.5 倍未満なら出さない（margin）。送る係は「ガス 1.2 倍 × 手数料の上限（base の 2 倍＋tip）」のガス代を受け取りが超えるときだけ送るので、
     いまの 0.039 ドルの小口（ガス 0.0325 ドル）は出しても送られない。出さずに intent_held に数える。
   - 同じ借り手・同じ形（市場・返済額・借り先・道の段数）は 10 分は出し直さない（repeat）。返済額が変わればすぐ出す。
3. STEP_BUDGET_SEC 150 → 50（1 回 152.66 秒を間隔の中に収める。依頼の寿命は 90 秒）。

## 未確認（正直に）
- **この PC には solc が無く、契約はコンパイルしていない。** 初めてのコンパイルはサーバーの関門（live/ai_live.py の compile_src、solc 0.8.24・optimizer 200）。
  通らなければ wiki の status/ai_live.json の units.fb_liq_moonwell_split_base に `error …` が出てデプロイされない（損は無い）。次の回にここを読む。
  気にしている所：`_liquidate` は元の外部関数と同じ変数の数（引数 8 スロット＋局所 5）なので stack too deep にはならない見込み。入口は引数 9 スロット＋2。
- 単位の試算は今までどおり「Multicall3.tryAggregate(false,[split(), CForkLiquidator.liquidate])」（owner を Multicall3 に置く override）で、本番の契約のバイトコードそのものではない。
  流れ（split() → 清算）は同じ。送る係が送る直前に本物の契約で eth_call・eth_estimateGas・閉じ込めの確認（CASH 以外が残らない・受け取り > ガス代）をする。
  デプロイされたら、次の回に契約のコード（eth_getCode を RPC の依頼で読む）を単位の試算に置き換える（本番と 1 バイトも違わない取引の試算にする）。
- デプロイ費用（Base、契約は約 7 KB）：未確認。送る係が見積もり、x_per_tx_usd の 2 倍・1 日の損失の上限を超えれば出さない。累計の確かめ済み純益は 0.0096 ドルで、費用の回収はまだ。
- 1 回に取れる額は分配口にたまった手数料まで（今は USDC 4.4・cbBTC 1,400 sats・WETH 0.0143）。mWETH が担保の借り手がいれば 1 回 1 ドル前後の利益になるが、いるかは未確認（成績表の candidates で見る）。

## 次に見る数字
status/ai_live.json の units.fb_liq_moonwell_split_base（gate・deployed・error）、成績表の intents・intent_held（margin・repeat・debt_not_cash）・sec（前 152.66）・budget_cut、status/ai_live_exec.json の sent・skipped。

## 前の回の依頼の答え（Fluid。読んだ結果）
- fb-20261219-2000-fluid-liqs-arbitrum（answered 20:00:25 JST）：topic 0x80fd9cc6…（LogLiquidate(address,uint256,uint256,address)）のログは 0x1fd68340〜0x1fdb171f（300,000 ブロック）で 0 件（残りは打ち切り）。
- fb-20261219-2000-fluid-liqs-base（20:03:51）：0x4451808〜0x449abe7（300,000 ブロック）で 0 件。-polygon（20:07:55）：0x5e6d890〜0x5e82498 で 0 件、その先は「service temporarily unavailable」。
- fb-20261219-2001-fluid-vaults-*（20:09〜20:10）：VaultFactory 0x324c5dc1 の totalVaults() は Arbitrum 97・Base 50・Polygon 29。
- 結論：清算のログが 3 チェーンとも 0 件（イベントの形は未確認のまま）で、まねる相手（受領書で純益の出た清算者）がいない。**Fluid は作らない**。清算者が台帳か流し見に出たら見直す。

## 12-19 22:55 追記：コンパイル・デプロイされた。単位は本番の契約そのものへの eth_call で確かめてから依頼にする
- wiki 22:48 JST 版 status/ai_live.json（updated 12-19 22:45 JST）：`fb_liq_moonwell_split_base: {base: deployed 0x1b00e4d88b725ec0ac61e244f4d95a6b87f49366}`
  ＝ サーバーの関門（静的検査・solc 0.8.24 のコンパイル・paper のプラス）を通り、送る係がデプロイした。上の「未確認：コンパイルしていない」は解けた。
  status/ai_live_exec.json（22:48 JST）は sent []・skipped {}（単位がまだ古いコードの回で、依頼なし）。
- 直し：`live_dry`＝プラスの候補ごとに、owner（0x721c2C3c…、公開のアドレス）→ 本番の契約の `liquidateAfterSplit(分配口, …, minProfit)` を eth_call（override なし・ガス上限 300 万）。
  送る係が送るのと 1 バイトも違わない取引。通らなければ依頼にしない（intent_held の live_dry）。小口（margin）で依頼を出さない回も確かめて、成績表に
  `live_dry`（ok／取り消しの理由の数）と候補ごとの `live_profit_usd`（本番の契約の戻り値）を残す ＝ 探す試算（CForkLiquidator＋Multicall3）との一致が数字で見える。
- RPC の依頼 `fb-20261219-2255-moonwell-split-live-check`（答え待ち・未確認）：契約のコード、owner()・morpho()・aavePool()・wnative()、owner でない送り主は NotOwner、owner からは split() を越えて清算の中まで届くこと。
- 次に見る数字：成績表の live_dry（ok が出るか。SplitFailed・NotOwner・empty_return が出たら契約か番地の読み違い）、candidates の live_profit_usd と profit_usd の差、sec（前 152.66・156.56）。

## 12-19 23:10 追記：依頼を止める線引き（margin）を直した
- 測定（wiki 23:02 JST 版）：positive_verified 3 → 4、intent_held は margin 1 ＝ ガス後プラスの候補を、自分で入れた線引きが止めていた。
- 原因：送る係の勘定は L2 のガス代だけ（eth_estimateGas × 1.2 ×（base の 2 倍＋tip））。22:45 の線引きは、単位のガス代（L2 の分 ＋ L1 の見積もり 0.02 ドル）を丸ごと 2.5 倍にしていた。
  候補の数字（ブロック 72,486,314）：利益 0.0392 ドル、ガス 1,439,494 × 0.006 gwei × 1,560 ドル ＝ L2 0.0135 ドル、L1 の見積もり 0.02 ドル。前の線 0.084 ドル（止まる）→ 後の線 0.034 ドル（出る）。
- 直し：`p_usd < INTENT_MARGIN ×（cost − L1_FEE_USD）` のときだけ止める（INTENT_MARGIN は 2.5 のまま）。ガス後プラス（L1 の見積もり込み）は今までどおり先に見ている。
- 送られる前に残る守り：単位の live_dry（本番の契約への eth_call）、送る係の直前の eth_call・閉じ込めの確認（受け取り > ガス代・CASH 以外が残らない）・1 回と 1 日の上限。
  minProfit は試算の利益そのもの（ガス代の 1.5 倍が利益を超えるので上限に張り付く）＝ 1 単位でも利益が減れば契約が取り消す。取り消しの損は L2 のガス代（約 0.014 ドル）。
- 見込み（未確認）：1 回 +0.02 ドル前後（利益 0.039 − L2 のガス 0.0135 − L1 の分）。次に見る数字：status/ai_live_exec.json の sent（tx・status・gas_usd）と skipped の理由。
