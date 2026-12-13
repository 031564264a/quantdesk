# 改善ループ 2026-12-13 22:30（JST、定時実行）：中継の提供元切り替え、arb 単位の getLogs、Aura 停止、新規 redeem_paper_liquity2・liq_window_gold

## 判定（status 13:15Z。前回 22:07 の push〈中継の OOM 修正〉はまだ取り込み前）
- 稼働：単体 8（arb-ink・arb-robinhood・arb-soneium・atomic-arb・keeper-aura・liq-monitor・liq-morpho・liq-paper）＋ runner（単位 10）。空き 197MB。中継 285MB（OOM 修正の反映待ち）、runner 132MB。
- 単体のうち 6 本は deploy/stopped.txt に入っているが、13:00Z の同期は「git reset 前に複製した古い同期スクリプト」で走ったため止める処理がまだ無かった。13:15Z 以降の同期で止まる見込み。

| bot | 判定 | 根拠 |
|---|---|---|
| liq_paper_aave | 機会待ち（一部は問題あり→直した） | arbitrum 2 shot（open、推定 +23.9）、polygon 2 shot（+29.2）。どれも lost 0。celo・mantle・plasma・fantom が全件エラー（下の修正1）。他の市場の connection refused は中継の OOM（前回修正済み、反映待ち） |
| liq_paper_morpho | 機会待ち | baseline 1,843（大半が不良債権）、shot 1（Ethereum、不良債権）。near_hf_1_05 は Ethereum 439、Monad 28、HyperEVM 27 |
| atomic_arb_arb1 | 基準データ（機会なし） | 10 回で opps 0 |
| arb_paper_robinhood | 機会待ち | errors 0、opps 0、他者の裁定 0 |
| arb_paper_ink・soneium・celo | 問題あり→直した | 全周回 errors（下の修正2）。soneium は模型だけの機会 最大 $0.008（実質なし） |
| keeper_paper_aura | 取れない→停止 | 6 チェーンとも pools=0。Aura は AIP-78（2026-04-12 可決、賛成 100%）で引き出しのみのモード・AURA 排出停止へ。earmark の対象がない |
| keeper_paper_convex | 機会待ち | runs 1、errors 1（中継の不調の時間帯）。次回確認 |
| keeper_probe_equilibria | 未起動 | 前回の push 取り込み待ち |
| u_deepseek_judge | infra不足 | status no_key：Secrets Manager の quantdesk/rpc に DEEPSEEK_API_KEY が無い → オーナー対応。DeepSeek の判定はまだ無いので食い違いの比較は無し |

## 直したこと 1：中継が「提供元の都合のエラー」を呼び出し元に返していた
- 仮説：同じチェーンに動く公開 RPC があるのに、1 つの提供元（dRPC 等）の「無料枠では使えない」エラーで bot が失敗している。
- 測定：liq_paper_aave の last_error が celo「the method eth_blockNumber does not exist/is not available」（11 件）、mantle「Request timeout on the free plan」（27）、plasma「chain is not available on free plan」（39）、fantom「{'code': 404}」（39）。rpc_relay.py は 429 と -32005 以外のエラーを提供元のせいとみなさず、そのまま返していた（月枠の残りが多い dRPC が毎回先に選ばれる）。
- 直したこと：is_plan_error（free plan・upgrade・not available・does not exist・not supported・method not found・401/403/404/-32601）で判定し、別の提供元に回す。メソッド単位の未対応はその提供元のそのメソッドだけ 1 時間外す、無料枠・URL 違いは提供元ごと 1 時間外す。全部断られた時は最後のエラーを返す。「範囲が大きすぎる」「execution reverted」は対象外。テスト test_router_fails_over_on_plan_errors。
- 期待：celo・mantle は公開 RPC（forno・publicnode・rpc.mantle.xyz）で動き始める。fantom は全提供元が 404 なら市場ごと外す（次回判断。Fantom は Sonic へ移行済み）。

## 直したこと 2：arb_paper_ink・soneium・celo の eth_getLogs が全周回で失敗
- 測定：runner の成績表で 3 単位とも errors 10/10、last_error「A maximum of 10 addresses is allowed」（publicnode の制限）。プールは 25〜80 個を address に入れていた。robinhood は別の RPC で通っていた。
- 直したこと：プールが 10 個を超える時は address で絞らずに Swap の topic だけで取り、手元のプールだけ残す（もともと未知のアドレスは捨てる作り）。小さいチェーンなので結果は小さい。robinhood は変えていない。

## 停止：keeper_paper_aura（unit.py の ENABLED=False）
- 結論：取れない。Aura の L2 BoosterLite は全プール shutdown（pools=0、claimable_ok 0）で、プロトコル自体が引き出しのみのモード。単体サービス qd-bot-keeper-aura は stopped.txt で止まる（サーバー側の手動停止は不要の見込み）。keeper 報酬は Convex（keeper_paper_convex）と Equilibria（keeper_probe_equilibria）で続ける。

## 新しい単位 1：redeem_paper_liquity2（清算以外：ステーブルの償還裁定）
- 仮説：Liquity v2 の BOLD は誰でも 1 ドル分の担保に償還できる（手数料 0.5%＋baseRate、6 時間半減）。DEX で BOLD が 1 − 手数料 − 0.1% より安く買える時間があれば、フラッシュスワップ → 償還 → 担保売却を 1 取引にして取れる（atomic_revert）。速さよりも「割引が手数料を超えたか」の計算で決まる。
- 稼いでいる主体：Dune の Liquity 公式クエリ 5156867「Redemptions」（08:39Z 実行）で 2026-12-05 17:23Z に rETH の償還（約 1,486 BOLD 分）。送り主と頻度はこの単位の redeemers（BaseRateUpdated ログの取引の from）で数える。
- 作り：10 分ごとに getRedemptionRateWithDecay()、Curve BOLD/USDC の get_dy（10,000 USDC → BOLD）、ガス代から推定純益。正なら shot。アドレスは docs.liquity.org の現行 mainnet（旧版 0xd99d… と取り違えないこと）。プールの coins() に USDC が無ければ止まる。
- 次：フォーク（Felix: HyperEVM、Nerite: Arbitrum、Quill: Scroll、Ēnosys: Flare、Ebisu: Plasma など。liquity.org/forks）を TARGETS に足す。競争の少ないチェーンほど割引が長く残るはず。

## 新しい単位 2：liq_window_gold（時刻が決まった窓：金の週末休場→月曜再開）
- 仮説（objective の重点 1）：金の参照価格は日曜 22〜23 時 UTC の再開でまとめて動く。PAXG・XAUt 担保の借り手が窓でまとめて HF<1 になるなら、時刻が分かっている分、用意して待てる。
- 作り：Morpho 公式 API で HF 0.90〜1.10 のポジションを取り、担保が金のものだけ残す。−1%・−2%・−3% の金価格の変化で HF<1 になる件数と借入額（stress）、PAXG・XAUT の週末の乖離（金曜終値比）、窓の中の shot と taken までの秒数。窓（日 21:00〜月 03:00 UTC）は 5 分ごと、ほかは 30 分ごと。初回の HF<1 は baseline。
- 今夜（日曜）22:00Z から最初の窓に入る。

## 次に確かめること
- relay：NRestarts が増えないか、mem、celo・mantle の errors が止まったか。fantom が全提供元で 404 なら markets.json から外す。
- arb_paper_ink・soneium・celo：errors が 0 になり、others_arb_tx（他者の裁定）が数えられているか。
- liq_window_gold：gold_positions が 0 でないか（0 なら Aave の PAXG 等へ）。月曜 03:00Z 以降に窓の結果。
- redeem_paper_liquity2：last.bold_buy_px、rate、redeemers。
- runner の成績表が入れ子になっている（runner.py が scoreboard.json 全体を board として読み直すため、再起動のたびに "board" の中に "board" が増える）。数字は外側に書かれるので読めるが、次回直す。

## 結論
- 取れる：未確定（liq_paper_aave の arbitrum・polygon の open shot 計 4 件、推定 +53 ドル。結末待ち）。
- 取れない：Aura の earmark（プロトコルが閉じた）。
- infra不足：DeepSeek 判定役の API キー（オーナー）。

出典：https://forum.aura.finance/t/proposal-orderly-protocol-wind-down-and-treasury-redemption-for-aura/879 、
https://gl.app/dao/aurafinance.eth/proposals/0x7f6c0d5a1577ca02c7cea36c82071bc1f453211279aa4b06887e9743898d241c 、
https://docs.liquity.org/llms-full.txt 、https://etherscan.io/address/0xf949982b91c8c61e952b3ba942cbbfaef5386684 、
https://www.liquity.org/forks 、https://dune.com/queries/5156867 、https://dune.com/queries/5158332（Sky の清算収入は 2026-02 以降 0 → Clipper の落札 bot は見送り）
