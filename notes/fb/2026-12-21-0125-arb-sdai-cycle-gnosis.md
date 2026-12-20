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
