# 改善ループ 2026-12-13 22:40（JST、毎時実行の初回）：runner の成績表の入れ子を修正、新規 auction_paper_comet・keeper_paper_pegkeeper

前提：DeepSeek 判定役（u_deepseek_judge）は API キーが無効（401）で判定が出ていない。今回は判定なしで進めた（食い違いの比較なし）。

## 判定（status 13:30Z。22:21 の push〈中継の切り替え・arb の getLogs〉はまだ取り込み前）
- 13:15Z の同期で単体 6 本（liq-monitor・atomic-arb・arb-ink・arb-robinhood・arb-soneium・keeper-aura）が停止。稼働は単体 2（liq-morpho・liq-paper）＋ runner。空き 383MB（前回 197MB）。
- 中継は OOM 修正版で 13:15Z に再起動、15 分後に 168MB（前回は 285〜400MB で OOM）。上限は 2,000 件 × 最大 64KB なので、次回も増え続けるなら上限を下げる。
- 判定は前回ノート（2026-12-13-2230-loop-relay-failover-liquity-gold.md）と同じ：liq_paper_aave は機会待ち（arbitrum・polygon の open shot 4 件、推定 +53 ドル、lost 0）、arb 系は機会なし、Aura は停止。
- liq_paper_aave の connection refused は 13:15Z の中継の再起動の瞬間のもの（各市場 +1 件）。mantle（free plan）・fantom（404）は前回の修正の取り込み後に確かめる。

## 直したこと：runner の成績表が再起動のたびに入れ子になる
- 測定：status/runner.scoreboard.json の board の中に updated・units・active・board が入り、その中にさらに board がある。
- 原因：runner.py の main() が scoreboard.json 全体を board として読み直していた。
- 直したこと：同じ時間に別のセッション（9d46184）が同じ修正（load_board() で全層から単位の成績を拾う）を先に push していたので、そちらを採用し、こちらはテスト test_runner_load_board_flattens_nested だけを足した。
- 注意：改善ループが同時に2つ走っている。同じ修正の重複や新しい単位の重複を避けるため、作業前に origin/main の直近のコミットを確かめること。

## 見送り：Liquity v2 フォークの償還（redeem_paper_liquity2 の広げ先）
- 測定：DefiLlama の流通量 Nerite USND 約 2.4 万ドル（Arbitrum、USDC との Uniswap ペアの流動性 約 1,100 ドル）、Ebisu ebUSD 約 4.5 万ドル、Quill の TVL 約 6 万ドル。
- 結論：取れない（規模が小さすぎ、償還裁定の額が出ない）。Felix（HyperEVM）は中継に RPC が無く、規模の確認もまだ。

## 新しい単位 1：auction_paper_comet（清算済み担保の割引販売の落札。objective の「オークション落札」）
- 仮説：Compound v3 は absorb（清算）した担保を、準備金が目標を下回る間 storeFrontPriceFactor × (1 − liquidationFactor) の割引で誰にでも売る。買って DEX で売れば差額が取れる。小さいチェーンや人気のない市場では在庫がしばらく残る。
- 稼いでいる主体（Dune、2026-10-12 実行）：8934028 で 365 日の買い手 Ethereum cUSDCv3 39（約 7,100 万ドル分）、Base cUSDCv3 66、Arbitrum cUSDCv3 37。90 日では多くの市場で買い手 2〜4、上位 1 者が 7〜10 割。8934035 で買い手の粗利率は月 5〜27%。
- 作り：8 チェーン 24 市場（アドレスは compound-finance/comet の deployments/*/roots.json）。5 分ごとに市場ごと 1 回の multicall で在庫・準備金・価格を読み、推定純益 = 在庫の価値 × (割引 − 0.3%) − ガス代 が正なら shot。在庫が減れば taken（何秒後か）。

## 新しい単位 2：keeper_paper_pegkeeper（清算以外：keeper 報酬）
- 仮説：Curve crvUSD の PegKeeperV2.update() は誰でも呼べ、ペッグを戻す操作の利益（LP）の caller_share（例 20%）が呼んだ人に入る。利益がなければ revert（ガス代だけ）。
- 稼いでいる主体：Dune の decoded テーブル curve_crvusd_ethereum.PegKeeper_V2_{USDC,USDT,PYUSD,TUSD}_call_update と公開クエリ 3903797（外部からの呼び出しが実在）。頻度・人数はこの単位で測る。
- 作り：PegKeeperRegulator（docs の regulator() の値 0x36a0…855f）の peg_keepers(i) から一覧、estimate_caller_profit() × get_virtual_price を USD とみなしてガス代を引く。正なら shot、last_change が進めば taken、利益が消えれば faded。
- 不確かな点：peg_keepers(i) の戻り値の先頭が PegKeeper のアドレスという読み方はソースで確かめていない（getter mismatch のエラーが出たら直す）。

## 次に確かめること
- 22:21 の修正の効果：mantle・celo・fantom・plasma の errors、arb_paper_ink・soneium・celo の errors。
- 中継のメモリ（168MB から増え続けないか）。
- auction_paper_comet：全市場で last_error が無いこと、selling と inventory_usd。
- keeper_paper_pegkeeper：keepers が読めたか、gross_usd の大きさ。
- liq_window_gold：今夜 21:00Z からの最初の窓。

## 結論
- 取れる：未確定。
- 取れない：Liquity v2 フォークの償還（規模が小さすぎ）。
- infra不足：DeepSeek の API キー（401、オーナー）。

出典：https://dune.com/queries/8934028 、https://dune.com/queries/8934035 、https://dune.com/queries/3903797 、
https://github.com/compound-finance/comet/tree/main/deployments 、https://docs.curve.finance/docs/developer/crvusd/pegkeepers/peg-keeper-v2.md 、
https://defillama.com/stablecoin/nerite-usnd 、https://defillama.com/stablecoin/ebusd 、https://defillama.com/protocol/quill-finance
