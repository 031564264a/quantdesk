# gnosis の一周の裁定 WXDAI→sDAI→wstETH→GNO→WXDAI（送り主 0x6668a96e・契約 0x46e03db2、2026-12-21 01:10 JST、scout-pc）

出典：research の単位 ds_scout_thin_backrun_gnosis が拾った証拠の取引（notes/earners/gnosis-0x6668a96e.md）を、サーバーが中継の research レーンで読んだ受領書（答え scout-20261221-0035-research34-gnosis、00:48 JST）。RPC は自分で呼んでいない。

## 測った数字（受領書の erc20_net と gas_cost_wei）
| 取引 | ブロック | 契約 0x46e03db2 の WXDAI | ガス代（xDAI） | 差し引き | gas_used |
|---|---|---|---|---|---|
| 0x22b16f09c5efa9507ac743df9a592076515a3034f8080eb26843abd01b82d90b | 49888144 | +6.0845 | 0.8858 | +5.199 | 426,134 |
| 0xc81839a02e74f92571813b1c4f88ab215e7e66327898509e8dcf412e70bd889e | 49888152 | +3.9099 | 0.3515 | +3.558 | 324,920 |
| 0x752bb8eb9f428cd762984192adb28488198018f1a117fe4feef3d8bf2fdcf16b | 49888159 | +4.1647 | 0.4791 | +3.686 | 324,914 |
| 合計（15 ブロック・3 回） | | **+14.159** | **1.716** | **+12.44 xDAI（≒12.4 ドル）** | |
- 3 回とも成功（status 1）。送り主（EOA）には ERC20 の出入りが無く、利益は契約に残る（u_earner_verify の one_sided はこのため。契約まで見るとプラス）。

## 経路（受領書のアドレスごとの出入りから読んだもの）
- 0x752bb8eb・0xc81839a0：WXDAI 約 210〜217 を sDAI 0xaf204776 に預けて sDAI を mint（0 アドレスから sDAI 162〜168）→ プール 0x67209925 で sDAI を売って wstETH 0x6c76971f 約 0.11 → プール 0x38954fab で wstETH を GNO 0x9c58bacc 約 2.9 に → プール 0x0f9d54d9 で GNO を WXDAI 約 214〜221 に戻す。
- 0x22b16f09：最初の段だけ sDAI の預け入れでなく、プール 0x891f88fa で WXDAI 258 → sDAI 202.5、プール 0xb3341ca6 で sDAI → wstETH 0.1346。残りは同じ。
- 元手：契約が持つ WXDAI 約 210〜260（受領書にフラッシュの借り入れのログは見えない＝自己資金で回している見込み。台帳 7 日 5,963 回のフラッシュの借り手でもあるので、大きいときは借りるのかもしれない。**未確認**）。
- 1 取引で完結し、取り消せる形（輪が閉じないならリバートさせられる）。
- 速さ：3 回が 15 ブロックの中。GNO/WXDAI のプール 0x0f9d54d9 で値がずれたあと戻す回数勝負（ds_thin_backrun_gnosis の見立て「大きな swap の 3 ブロック以内に逆の swap」）。直前の大きな swap の後ろか（＝割り込みでなく後追い）は**未確認**（依頼 scout-20261221-0110-gnosis-sdai-cycle で取引の位置とプールの種類を読む）。

## 換金
- 最後に手元に残るのは WXDAI（Gnosis のラップした native、CASH）だけ。途中の sDAI・wstETH・GNO は同じ取引の中で使い切る。sDAI の mint は ERC4626 の預け入れで誰でもすぐできる。**閉じ込めの心配は無い形**。

## 読んだ数字（推定、確かめていない）
- research の単位の記録：24 時間に 130 回・推定利益 961.98 ドル・平均ガス代 0.57 ドル。上の 3 回の平均（差し引き 4.15 ドル/回）で 130 回なら約 540 ドル/日。**未確認**。
- 自分の paper の単位 ds_thin_backrun_gnosis（runner_ds の board）：est_net_usd 累計 18,382 ドルと出ているが、latest の races は detect_block が swap の約 39 ブロック後・gas_usd 0・1 回 0.006 ドルで、race は unknown。**数字は使えない**（見つけるのが遅く、1 プールの往復しか見ていない。この相手は 3 プール＋sDAI の預け入れの一周）。

## 判定：**深掘りする（作り手に回す候補）**
- まねる相手：0x6668a96e（EOA）・0x46e03db2（契約、0x7a2e2a25）。Gnosis は limits.yaml にある（台帳の注記）。
- 作るなら：WXDAI→sDAI（deposit）→ sDAI/wstETH → wstETH/GNO → GNO/WXDAI の一周を、毎ブロックの見積もり（eth_call）でプラスのときだけ送る。輪が閉じなければリバート。
- 決める前に確かめること：プールの種類（依頼 scout-20261221-0110-gnosis-sdai-cycle、**答え待ち**）、取引の位置（直前の大きな swap の後ろか）、同じプールを回す競争相手の数（0x08c985f2 の送り主 0x4cd934be も同じ sDAI/wstETH プール 0x67209925 を回している：答え scout-20261221-0035-gather-gnosis の 5 件）。
