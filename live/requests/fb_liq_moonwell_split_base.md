# 本番の申請：fb_liq_moonwell_split_base（Base・Moonwell の分配口 split() のあとの清算）

判定 12-19 23:00 JST（paper-judge・Opus、作り手 Fable/builder-pc とは別の回）。live-release の 1A を満たすので promote。申請の用意まで。
live/ai_reviewed.json・承認ファイル・live/limits.yaml には触っていない。送るのは live/ai_live.py の関門（paper の positive_verified・静的検査・コンパイル・送る直前の試算・閉じ込めの確認・1 回と 1 日の上限・停止スイッチ）。

## 手口と出典
- Moonwell（Compound 型）の借り手を、分配口（金庫の feeRecipient）の公開の関数 split() を呼んで市場の現金を戻してから清算する。担保の mToken を redeem → プールで借入の資産に売る → フラッシュローン（Morpho 手数料なし／Aave）を返す。
- 契約は確かめ済みの fb_liq_moonwell_base/live/Contract.sol（CForkLiquidator）の写し＋入口 liquidateAfterSplit（owner だけ）。出典・まねた相手は bots/fb_liq_moonwell_split_base/unit.py の先頭のコメントと manifest.yaml。

## paper の証拠（wiki a60414bb、12-19 22:31 JST の status/runner_ds.scoreboard.json）
- runs 213・opportunities 43・positive_verified 3・est_net 合計 0.0096 ドル・errors 44（rpc_denied 39 が大半）。
- latest の候補：借り手 0xbb9e3a27…、mDebt 0xedc817a2（USDC）・mColl 0xf877acaf（cbBTC）、返済 0.589 ドル、利益 0.0393 ドル − ガス 0.0325 ドル（eth_estimateGas 1,327,833、ブロック 72,482,189）＝純益 0.0068 ドル。
- 受け取りは借入の資産 USDC（CASH）。担保は同じ取引の中で全部売り、売れ残り（SwapShort）はリバート → 閉じ込めなし。

## 1 回の最大損失とその保証
- guarantor: atomic_revert。split() の失敗（SplitFailed）・利益不足（NotEnoughProfit）・換金不足（SwapShort）・清算/redeem の失敗はすべてリバート。失うのはガス代だけ。
- 入口・rescue は owner だけ。コールバックは morpho/aavePool/curPool かつ active==1 のときだけ。
- 今の Base の手数料で 1 回のガス代は約 0.03〜0.04 ドル。上限は ai_live の x_per_tx_usd（0.5 ドル）と max_gas_gwei（base 0.5）。

## 期待値
- 1 回の純益は数セント未満（小口の借り手）。ai_live は「ガス上限 1.2 倍 × 手数料の上限」のガス代を受け取りが超えるときだけ送るので、今の候補の多くは送られず intent_held になる見込み。大口の借り手（shortfall 26,900 ドルの 0xbb9e3a27 は返済の上限で小口に見えている）で返済額が上がれば利益も増える。
- デプロイ費用（Base で数セント）を累計で回収できるかは未確認。

## 必要な残高・止める条件
- KMS のアドレスの Base の ETH（ガス代）だけ。運用資金はフラッシュローンなので不要。
- 停止スイッチ /etc/quantdesk/KILL、1 日の損失 n_daily_loss_usd、ai_live の 1 日の回数。

## テスト
- tests/test_fb_liq_moonwell_split_base.py 18 passed（PC、12-19 23:00）。フォークでの再現は未実施（未確認）。

## オーナーがやること
- なし（ai_live の自動の経路。ai_reviewed には載せていない）。止めたいときは bots/fb_liq_moonwell_split_base/DISABLED か停止スイッチ。
