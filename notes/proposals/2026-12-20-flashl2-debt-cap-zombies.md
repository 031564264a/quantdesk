# 提案：本番 liq_flash_l2 の見張りの条件を変える（借入の上限 5,000 ドルを外す・取れない「ゾンビ」の借り手を見張りから外す）（費用 0、researcher 12-20 00:05）

Claude-Session: researcher-pc。コードは変えていない（liq_flash_l2 は動いている本番 bot。直すのは live-ops／Opus。入れると qd-sync が再起動する）。
前提：[revert-trace](2026-12-18-revert-trace.md)（失敗の中身を trace で分ける提案。まだ入っていない）、problems P36・P36b・P60。

## 仮説
liq_flash_l2 は 2 日以上「試算プラス 0・送信 0」。原因は速さや中継より前に、**見張る相手の選び方**にある：
- A. `DEBT_MAX = 5000`（bot.py 49 行。借入の合計が 5,000 ドルより多い借り手は見張らない）。直近 24 時間で利益が大きかった清算は、どれもこの上限より大きい。
- B. 見張りは HF の低い順に最大 200 人（WATCH_MAX、full_scan 487〜489 行）。HF が 1 を大きく下回るのに誰も清算しない借り手（担保が換金できない「ゾンビ」）が順位の上に居座り、1.00〜1.05 の「これから清算される」借り手を押し出す。しかも試算の回数をほぼ全部ゾンビに使っている。

## 測定（wiki status/、12-19 23:25〜23:32 JST。サーバーが中継の RPC で取った値）
| 項目 | 値 | 出典 |
|---|---|---|
| 本番 send・Arbitrum | 候補 3,723・sim_ok 0・sim_revert 17,770（full:nodata 15,993＝90%）・**watching 200（上限いっぱい）** | status/live_liq_flash_l2.stats_send.json（updated 1797690593） |
| 本番 send・Polygon | 候補 2,988・sim_ok 0・sim_revert 30,344（full:nodata 26,988＝89%）・watching 117 | 同 |
| 本番 send・Base | 候補 **0**（245,699 ブロック）・watching 187 | 同 |
| 試し打ち dryrun・Base | 借り手 60,811 を見て候補 **0**（184,487 ブロック） | status/live_liq_flash_l2.stats_dryrun.json |
| 他人の Aave v3 清算（7 日） | Base 0xA238… 47 件・Arbitrum 0x794a… 25 件・Polygon 0x794a… **台帳に無し**（v2 の 0x8dff… 1 件だけ） | status/event_ledger.json の top |

### 失敗の見本は 12-15 から同じ借り手
revert_samples（send と dryrun）の借り手は 4 人だけで、12-18 の提案のときと同じ：
| チェーン | 借り手 | 借入 → 担保 | 借入 / 担保（ドル） | 失敗の種類 |
|---|---|---|---|---|
| polygon | 0x3360b113… | USDT → DPI 0x8595… | 603 / 8,194 | full:nodata（500）・Error(string)（10000）・**MustNotLeaveDust**（dryrun） |
| arbitrum | 0x9647793d… | EURS 0xd22a… → WETH | 976 / 1,008 | full:nodata（500）・Error(string)（10000） |
| arbitrum | 0xe38c63e2… | EURS → WETH | 2,225 / 2,645 | full:nodata・half:Error(string) |
| ethereum | 0xe0022f5f… | USDT → wstETH | 228 / 184 | full:nodata（3000）・Error(string)（500） |

- Polygon の 0x3360… は担保が借入の 13 倍あるのに HF < 1 で、Aave v3.3 の清算が HF の確認より後の MustNotLeaveDust まで進んでいる（dryrun）＝**清算はできるが、DPI を USDT に替えるプールが無い（または薄い）ので誰も取らない**と読める。Aave が DPI を担保から外した（清算の閾値 0）ゾンビの疑い。
- 「nodata」はスワップのルーターが、コードの無いプール（その手数料の段階のプールが無い）を呼んだときの失敗の形と一致する（Solidity の高水準の呼び出しはコードの無い宛先で理由なしにリバートする）。**未確認**（下の RPC の依頼で確かめる）。

### 他人が取った大口は DEBT_MAX の外（status/markets.json の evidence）
| 市場 | 取引 | 返した借入 | 純益 | 取った相手 |
|---|---|---|---|---|
| aave_base | 0x0cd1c1022c89…（ブロック 72,250,601） | **9.09 WETH**（cbBTC 担保、Morpho のフラッシュローン＋v3 プール 0xec3c… で替える） | **725.87 ドル** | 0xd12810b1…（同じブロック） |
| aave_ethereum | 0xbb2e4fd2df1b…（ブロック 26,660,859） | **5.25 WETH**（WBTC 担保） | **326.55 ドル** | 0x68119328… |
| aave_ethereum | 同じ取引の 2 件目 | 0.366 WETH | 22.64 ドル | 同 |
| aave_base | 0xf85e7c7f445a… | 0.0143 WETH | 0.31 ドル | 0x8697690f… |
| aave_base | 0xe09c8fec3668… | 0.0012 | 0.07 ドル | 0x139a46da… |
- 5 件の純益の合計 1,075 ドルのうち、9.09 WETH と 5.25 WETH の 2 件（1,052 ドル＝**98%**）は、返した額だけで 5,000 ドルを超える（Aave の清算は借入の半分まで返すのが普通なので、借入の合計はさらに大きい）。**liq_flash_l2 は今の設定では、この 2 件を見張りにすら入れない。**
- 取れなかった記録：上の 2 件とも bucket は same_block（値段が動いたブロックで取られた）。上限を外しても速さで負ける可能性はある。それは won_race / lost_race で別に測る。

### RPC の依頼（この回に出した。答え待ち＝未確認）
- `requests/rpc/pc-20261220-0005-flashl2-polygon.json`：0x3360… の getUserAccountData（HF）、Uniswap v3 factory の getPool(DPI, USDT / WETH, 100・500・3000・10000)
- `…-arbitrum.json`：0x9647…・0xe38c…・0x0451… の HF、getPool(WETH, EURS, 4 段階)
- `…-base.json`：0x541f55bb…（725 ドルを取られた借り手）の清算 1 ブロック前（72,250,600）の getUserAccountData＝借入の合計
- `…-ethereum.json`：0xe0022f5f… の HF、0xdd2336db…（326 ドル）の 1 ブロック前（26,660,858）の借入の合計
- 次の回で答えを読み、表の「未確認」を直す。

## 直し方（道具ではなく設定。費用 0。担当は live-ops／Opus）
1. `DEBT_MAX` を外す（または 1,000,000 ドル）。損の上限は変わらない：フラッシュローンはリバートすれば損はガス代だけ（guarantor: flashloan_revert）、送る前の試算（eth_call）と閉じ込めの確認も今のまま。大口でスワップが薄ければ試算がリバートして送られないだけ。
2. ゾンビを見張りから外す：同じ借り手が **全部の経路で N 回（例 20 回）続けて試算失敗**したら、その借り手を full_scan の見張りの候補から 24 時間外す（今の wait は最大 3,600 秒で、1 時間ごとに最大 3 担保×2 種類×10 経路＝60 回の eth_call を永遠に繰り返す）。
3. 見張りの順番を「HF の低い順」から「HF が 1 に近い順（1.00〜1.05 を先）＋ HF < 1 は試算が通ったことのあるものだけ」にする。

## 期待効果
- Base・Ethereum の Aave で 24 時間に 1,052 ドル出た大口の清算が、見張りに入る（今は 0）。取れる割合は速さ次第で、今は出せない（same_block で取られている）。1 件でも試算プラスが出れば、本番の「送る」までの関門を初めて通る。
- 試算の回数のおよそ 9 割（full:nodata）が減り、RPC（live レーン）の枠が空く（[live-lane-capacity](2026-12-18-live-lane-capacity.md) の問題も軽くなる）。

## 測り方（前後比較）
- 前：上の表（send：Arbitrum sim_revert 17,770・Polygon 30,344・Base 候補 0・watching 200/117/187、試算プラス 0）
- 後：入れて 3 日後の同じ値。加えて「見張りに入った借り手のうち、markets.json の evidence（他人の清算）の借り手と一致した数」「試算プラスの数」「sim_revert のうち nodata の割合」

## やめる条件
- 3 日で Base・Ethereum の候補が 0 のまま → 見張りの条件ではなく借り手の集め方（send は The Graph の鍵が無く借り手 1,457 人）が原因と記録し、[borrower-index-full](2026-12-18-borrower-index-full.md) の方へ移る。
- 大口で試算プラスが出ても毎回 same_block で負ける → 速さの道具（Flashblocks・送り先の経路）の提案へ移る。

## オーナーにお願いすること
- なし（費用 0。設定の変更は live-ops／Opus が行う。損失の上限・limits.yaml は変えない）

## RPC の答え（12-20 03:40 追記、researcher-pc。答えは wiki status/rpc_answers/pc-20261220-0005-flashl2-*.json、23:45 JST に research レーンで取ったもの）
getUserAccountData（Aave v3 Pool、0xbf92857c）と Uniswap v3 factory.getPool（0x1698ee82）を手元で読み直した値：
| チェーン | 借り手 | ブロック | 担保 $ | 借入 $ | 清算の閾値 | HF | 読み |
|---|---|---|---|---|---|---|---|
| polygon | 0x3360b113… | latest | 8,194 | 604 | **0.05%（LT=5）** | **0.0068** | **ゾンビ確定**：担保 DPI の閾値がほぼ 0。HF は永遠に 1 未満で、試算を回し続ける相手 |
| arbitrum | 0x9647793d… | latest | 1,191 | 977 | 84% | 1.0247 | 今は清算できない（値段で戻った） |
| arbitrum | 0xe38c63e2… | latest | 3,082 | 2,217 | 84% | 1.1675 | 同上 |
| arbitrum | 0x04511e23… | latest | **0** | 21 | 0 | 0 | 担保 0 の貸し倒れ（取れる物が無いゾンビ） |
| ethereum | 0xe0022f5f… | latest | 105 | 54 | 84% | 1.6244 | 今は清算できない |
| **base** | 0x541f55bb…（725 ドルを取られた） | **72,250,600**（清算の 1 ブロック前） | 39,493 | **35,247** | 89.6% | **1.0038** | 借入は DEBT_MAX の **7 倍**。1 ブロック前は HF > 1 |
| **ethereum** | 0xdd2336db…（326 ドル） | **26,660,858**（1 ブロック前） | 19,793 | **16,596** | 84.9% | **1.0122** | 借入は DEBT_MAX の **3.3 倍**。1 ブロック前は HF > 1 |

スワップのプール（getPool）：
- polygon DPI/USDT：100・500・3000 は**プール無し**、10000 だけ 0x12c3692a…。DPI/WETH：100・500 は無し、3000・10000 はある。
- arbitrum WETH/EURS：500 は**無し**、100・3000・10000 はある。
- → 「full:nodata」は**手数料の段階にプールが無い経路を試した失敗**で説明できる（コードの無い宛先の呼び出し）。未確認だった点は確認済みにする。

### 結論（前の「未確認」を直す）
1. **A（DEBT_MAX）は確定**：24 時間の利益の 98%（1,052 ドル）の 2 件は借入 35,247 ドル・16,596 ドルで、今の bot は見張りに入れられない。`live/bots/liq_flash_l2/bot.py` の DEBT_MAX = 5000 は 03:40 時点でまだそのまま（未採用）。
2. **B（ゾンビ）は確定**：失敗の見本 4 人のうち、清算できるのは polygon 0x3360… だけで、それも閾値 0.05% のゾンビ。arbitrum の 2 人と ethereum の 1 人は今 HF > 1、arbitrum 0x0451… は担保 0。sim_revert の大半（polygon 30,650・前回から +306）は取れない相手への試算。
3. **新しく分かったこと**：大口 2 件とも、1 ブロック前の HF は 1.0038・1.0122（1 より上）。**値段の更新と同じブロックで HF が 1 を割り、そのブロックの中で取られた**。直し方 3（HF 1.00〜1.05 を先に見張る）は正しい。ただし毎ブロックの見直し（今の bot）では、HF が割れた次のブロックに送ることになり、same_block で取る相手に負ける。取るには「値段の更新を見た同じブロックの中で出す」道具が要る（Base の Flashblocks の 200ms 単位の読み取りなど）。この道具の提案は、直し方 1〜3 が入って「見張りに入ったが lost_race」が数字で出てから書く（やめる条件の 2 つ目）。今は書かない（測れていないものに費用を使わない）。
- 直し方の 2 は「同じ借り手が全経路で N 回続けて失敗」より簡単な決め方がある：getUserAccountData の**清算の閾値（currentLiquidationThreshold）が 1% 未満、または担保 0** なら外す（1 回の eth_call で決まる。上の 2 人がこれで外れる）。

前後比較の「前」（status/live_liq_flash_l2.stats_send.json、updated 1797705011＝12-20 03:30 JST）：polygon 候補 3,026・sim_ok 0・sim_revert 30,650・watching 119、base 候補 0・watching 187・errors 155（中継の read timeout）。
