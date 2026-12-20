# fb_arb_sdai_cycle_gnosis：Gnosis の一周の裁定（WXDAI→sDAI→wstETH→GNO→WXDAI）を paper で測る（2026-12-21 01:25 JST、builder-pc）

## 仮説
- scout-pc が受領書で確かめた相手（送り主 0x6668a96e・契約 0x46e03db2、notes/earners/2026-12-21-gnosis-sdai-cycle.md）は、
  大きな swap で GNO/WXDAI（0x0f9d54d9）がずれたあと、4 段の輪で 1 回 3.9〜6.1 WXDAI を取っている（3 回で差し引き +12.44 xDAI）。
- 同じ輪を、ブロックの終わりごとの準備金で試算すれば、機会がいつ開いていつ消えたかが分かり、30 秒おきの自分が先に見られたかを数で出せる。

## 読んだ数字（RPC は自分で呼んでいない。サーバーの答え）
- 答え scout-20261221-0035-research34-gnosis（00:48 JST、中継の research レーン）の受領書 14 件：
  - 相手の 3 回は gas_cost_wei ÷ gas_used で **1,081〜2,079 gwei**（0x22b16f09 2,078.6、0xc81839a0 1,081.7、0x752bb8eb 1,474.7）。
    同じ答えの他の取引は 0.1〜0.5 gwei ＝ 相手はガスの競りで順番を取っている。
  - 粗利に対するガス代の割合：14.6%・9.0%・11.5%。
- 12-18 の答え scout-20261218-1630-gather-gnosis では、同じ契約 0x46e03db2 が別の送り主（0xb04dfaa5・0xb672ef11・0xe5c7c128）から 0.1〜1.7 gwei で
  +0.0004〜+2.92 WXDAI を取っていた。同じプール群を回す別の契約も 4 つ（0x34e9509f・0x1afe4be1・0x6a000f20・0x4215b950）。
- ds_thin_backrun_gnosis の races が 0x0f9d54d9 を v2 の Swap のログ（0xd78ad95f）で拾っている ＝ 0x0f9d54d9 は v2 型（runner_ds の board）。
  残り 4 プールの型は **未確認（依頼 scout-20261221-0110-gnosis-sdai-cycle・fb-20261221-0120-gnosis-cycle-pools の答え待ち）**。

## 作ったもの
- bots/fb_arb_sdai_cycle_gnosis/（unit.py・manifest.yaml）、tests/test_fb_arb_sdai_cycle_gnosis.py（9 件、ネットワークなし）。
- 30 秒ごと：5 プールの Sync/Swap のログ → ブロックごとの準備金 → 輪 A・B と逆回りの最適な投入額（三分探索、v2 の整数計算）と sDAI の
  previewDeposit/previewRedeem → 純益（WXDAI、ガス 40 万 × min(gasPrice, 5 gwei)）。消えたブロックと自分の見た時点で won/lost/unknown。
- 自分の est_net_usd に入れるのは won_race の分だけ。相手の受領書の利益は数えない。
- 本番用の契約は無い（この PC に solc が無い。相手は自己資金 210〜260 WXDAI で回している見込み）。guarantor は none。

## 結論（今の時点）
- 根拠のある相手・輪・換金（最後は WXDAI だけ）はそろった。速さは不利（相手は 1,000 gwei 超、こちらの上限 5 gwei、30 秒おき）。
- 測るもの：race_cum の won_race と lost_race、taker_is_earner、best_in_window.net。runs 300 で opportunities 0 か won 0 なら止める。
- 次の段（won が出たら）：Balancer V2 の vault（手数料 0）で借りて輪を回し、届かなければ取り消す契約（atomic）。solc のある場所で作る。

## 01:40 追記：プールの型の答えで直した（答え scout-20261221-0110-gnosis-sdai-cycle、01:16 JST、中継の research レーン）
- 測定：0x0f9d54d9 だけが v2（token0 GNO・token1 WXDAI、fee() はリバート）。0x38954fab（wstETH/GNO・fee 3000）・0x67209925（wstETH/sDAI・3000）・
  0x891f88fa（sDAI/WXDAI・500）は Uniswap v3（コード 22,143 バイト、工場 0xe32f7dd7…89b1 が埋め込み）。0xb3341ca6 は token0 が無く fee() が 12,000,000＝別の型。
- 受領書のログ：0x22b16f09・0x752bb8eb とも**ブロックの 3 番目**（transactionIndex 0x3）。0x752bb8eb に Balancer V2 の vault の FlashLoan（0x0d7d75e0）＝借りて回す。
  priority fee 2,078.6 gwei・1,474.7 gwei。
- 直したこと：前の版（01:25 push）は 5 プールを全部 v2 として数えていた＝v3 の 3 プールで getReserves がリバートして輪が組めない形だった。
  v3 の段を QuoterV2 の quoteExactInput（そのブロックの状態）に変え、輪を A・A_rev・C（v3 で WXDAI→sDAI）・C_rev の 4 つにした。0xb3341ca6 は外した。
- QuoterV2 の番地は**未確認（依頼 fb-20261221-0145-gnosis-quoter の答え待ち）**。無ければ quoter_missing で何もしない。

## 01:50 追記：答え fb-20261221-0120-gnosis-cycle-pools（01:30 JST、中継の research レーン）で確かめ直した
- 工場：0x0f9d54d9 = 0xc35dadb6（SushiSwap v2、手数料 0.3%）。0x38954fab・0x67209925 = 0xe32f7dd7（Uniswap v3）。
  **0x891f88fa = 0xf78031cb（Uniswap ではない v3 型）** → Uniswap の QuoterV2 の path では別のプールを読んでしまうので輪 C を外した。
  0xb3341ca6 = Curve（coins(0) wstETH、工場 0x98ee851a、ログ 0x143f1f8e は TokenExchange）→ get_dy で読む輪 D・D_rev を足した（相手の 0x22b16f09 の 2 段目と同じプール）。
- sDAI：asset() = WXDAI、previewDeposit(1e18) = 0.785770、previewRedeem(1e18) = 1.272638。gasPrice 0.0010 gwei（0xf4259）。ブロック 0x2f93f7f（49889151）。
- 相手契約 0x46e03db2 の WXDAI の Transfer（入り 1,136・出 1,132、ブロック 49886053〜49889151 ≒ 4.3 時間）を取引ごとに差し引き：
  628 取引、プラス 618。1 WXDAI 超は 6 件（+6.08・+4.17・+4.16・+3.91・+2.78・+2.73）、0.1 超は 13 件、残りは 1 セント前後。
  -34.17 の 1 件は引き出しと見られる（**未確認**）。それを除いたプラスの合計 ≒ +24.6 WXDAI/4.3 時間（ガス代は引いていない。大きい回はガスに粗利の 9〜15%）。
- 結論：利益は「大きな swap の後の数回」に集中している（6 件で 23.8 WXDAI）。1 セントの回は数えるだけで、MIN_NET 0.05 で切る。

## 02:00 追記：QuoterV2 の番地が違った（答え fb-20261221-0145-gnosis-quoter、01:46 JST）
- 測定：eth_getCode(0x7e9cb3499a6cee3babe5c8a3d328ec4a7a9c5dbd) = "0x"（コード無し）、quoteExactInput の 5 呼び出しは全部 result 無し。
- 処置：ENABLED = False（このままでは quoter_missing で何もしない）。候補 6 つのコードと試しの見積もりを依頼（fb-20261221-0200-gnosis-quoter-cands）。
- 次の回：答えでコードがあり quoteExactInput が値を返す番地に QUOTER を直して ENABLED = True。無ければ v3 の 2 段を slot0・liquidity・tick から手元で出す形に変える。

## 02:15 追記：quoter をやめ、v3 の段を手元の整数計算にした（ENABLED = True に戻す）
- 仮説：Uniswap v3 の SwapMath・SqrtPriceMath・TickMath を写した整数計算なら、quoter の番地が無くても v3 の段を正しく出せる。0x891f88fa（工場 0xf78031cb）も同じ型なら読める。
- 測定（手元。RPC は呼んでいない。データは答え scout-20261221-0110-gnosis-sdai-cycle の受領書のログ）：
  相手の取引 0x22b16f09…（49888144・位置 3）と 0x752bb8eb…（49888159・位置 3）の v3 の Swap 4 件（0x38954fab ×2・0x67209925・0x891f88fa）を、
  後の sqrtPriceX96・liquidity と額から前の値を戻して同じ投入で計算 → 出る額が **4 件とも 1 wei の違いもなく一致**（手数料 3000・3000・3000・**500**）。
  ログの tick（32895・73173・32832・2418）も手元の tick_at_sqrt と一致。sqrt_at_tick(0/MIN/MAX) は定数どおり、19 個の tick で相対誤差 2.4e-20 以下。
  → 0x891f88fa は手数料 0.05% の v3。手数料を 500 以外にすると 0.04〜0.95% ずれる（区別できる）。
- 変更：QUOTER を消し、V3Pool（slot0・liquidity を最初に、tickBitmap・ticks は越える分だけ eth_call）を足した。区切りは 24 段まで、埋まらない額は 0。
  0x891f88fa を POOLS に戻し、輪 B・B_rev（預け入れの代わりに 0x891f88fa）と D2・D2_rev（相手の 0x22b16f09 と同じ段）を足した。起動時に 3 プールの token0・fee・tickSpacing を読む。
- 前後：前 = 試算 0 回（quoter_missing で止まる）。後 = テスト 14 件（相手の Swap の再現・区切りを越えて空の範囲で止まる・にせチェーンで won/lost_race）が通る。サーバーでの数字は次の回の stats で比べる。
- 依頼：fb-20261221-0215-gnosis-v3-state（3 プールの slot0・liquidity・fee・tickSpacing・token0 と、49888900 の slot0＝古い状態が読めるか）。**未確認**（答え待ち）。
- 依頼 fb-20261221-0200-gnosis-quoter-cands は使わなくなった（答えが来たら番地だけ記録する）。

## 02:35 追記：答え fb-20261221-0215-gnosis-v3-state（02:15 JST、中継の research レーン）とサーバーでの最初の 30 回
- 3 プールの最新の状態：0x38954fab fee 3000・tickSpacing 60・token0 wstETH・tick 33085・liquidity 0xae2db367…（相手の 49888144 の Swap と同じ値＝その後 LP の出入りなし）。
  0x67209925 fee 3000・60・token0 wstETH・tick 73257。**0x891f88fa fee 500・tickSpacing 10・token0 sDAI・tick 2408**（手元の再現で当てた 500 と一致）。
  4 つの slot0（最新 3・ブロック 49888900＝0x2f93e84 の 1）の sqrtPriceX96 から手元の tick_at_sqrt で出した tick が、返った tick と **4 件とも一致**。古いブロックの状態は research レーンでは読めた。
- 答え fb-20261221-0200-gnosis-quoter-cands：0x61ffe014・0xb27308f9・0x3d4e44eb・0x82825d05 はコード無し。0x78d78e42・0xc6d25285 はコードありだが quoteExactInput はリバート（quoter ではない）。→ 手元の計算にしたのは正しかった。
- サーバー（wiki 17:30 UTC 版の runner_ds.scoreboard）：新しい版で 30 回、errors 1（中継の接続切れ）、v3_calls 7/回、最新ブロック 49889843 の最良は輪なし（net -0.0）、**active_blocks 0 が続く**。
  → 絞り込みのログが本当に 0 件か、形が違うのかを依頼 fb-20261221-0235-gnosis-cycle-logs で確かめる（**未確認**、答え待ち）。0 件が本当なら、この約 15 分の 30 回（約 180 ブロック）にプールの動きが無かっただけ。
- 02:48 追記：wiki 17:45 UTC 版で 143 回（新しい版で約 60 回・約 360 ブロック）、active_blocks は 0 のまま、errors 1、最新ブロック 49890016 の最良も輪なし。
  相手は 4.3 時間に 628 取引していたので 360 ブロックで 0 件は疑わしい。返ったログの件数（logs_n）と幅（log_window）を stats に足した（挙動は変えない）。答え 0235 で原因を決める。
