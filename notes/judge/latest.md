# 判定 2026-12-23 08:00 JST（Opus・paper 判定役、PC）

前回は 12-23 07:00。数字は wiki 07:44 版（前の値は 06:51 版。2 つだけ 07:29 版と書いた）。research: 1 の単位は判定しない。

**promote 0・demote 0・fix 3（LiquidLoans のログの断り・frxUSD v4 の契約の印・Benqi）・ほかは wait。** 本番の点検は ok（problems 0、07:30）。受領書のある送信は前回から 0 件。

## 新しい契約を 3 つ、最後まで読んだ（どれも審査済みには載せていない）
| 単位 | 契約（sha256 の頭） | 読んだ結果 | 載せない理由 |
|---|---|---|---|
| fb_liq_moola_celo（Celo） | 5ff839e3 | 条件 (a) を全部満たす。owner だけ・呼び戻しは決めた貸し手といま呼んでいるプールだけ・実行中の印あり・不足は取り消し・残りは owner へ・delegatecall なし。relay() の番地は依頼の中身で決まるが、送る前に表と比べる | 下に書いた許可の確認待ち |
| fb_keeper_liquidloans_pls（PulseChain） | 22b7fedc | 条件 (a) を満たす。owner だけ・呼び戻しなし・清算先と売り場は constructor で固定・minOut 未満は取り消し・全部 WPLS で owner へ | constructor の番地と WPLS の symbol・decimals が未確認（RPC の依頼 judge-20261223-0800-cash-pls の答え待ち）。CASH・NATIVE_CG に pls が無い |
| fb_peg_frxusd_v4_eth（Ethereum） | dca15f6d | unlockCallback と uniswapV3SwapCallback は呼び元を確かめるが、実行中の印が無い。どちらも呼んだ相手だけを呼び返す相手なので、穴は見つけていない | 条件 (a) を満たさない（07:00 の fb_keeper_liquity2_eth と同じ扱い） |

### fb_liq_moola_celo：オーナーに確かめてほしいこと
- 載せると live/feed_burst.py が、**清算できると確かめる前に** 1 回の更新で 3 本送る。CLAUDE.md の「直前の eth_call が成功」の守りから外れる形で、CLAUDE.md にこの例外は書かれていない。
- 許可（12-23「きょかします」）はコミット 0c3197697 とノートの記録でだけ読めた。この役は自分では確かめられないので、載せるのを止めた。
- 損の上限はコードにある：1 日 3 ドル・1 回 2 ドル・停止スイッチ。owner の CELO は 0（07:14、作った役の値）なので、待つ間に逃す機会は無い。
- Celo のこの市場は 24 時間で 4 件・純益 855 ドルだが、遅い割合は 0（全部すぐ取られた）。勝てるかは分からない。

## fix
1. **fb_keeper_liquidloans_pls（P159）**：errors 43 / 76。うち 39 は 46 回目（07:29 版）までの、状態の上書きの断り（07:20 に作った役が中継を直した）。その後の 30 回で 4 件増え、残っている記録は「eth_getLogs spans at most 10 blocks a call」。中継でこの断りを別の提供元へ回す。後の値は次の回。
2. **fb_peg_frxusd_v4_eth**：作り手へ。呼び戻し 2 つに実行中の印（take の間だけ立つ）を足す。機会 34・プラス 0（83 回）。いちばん近いのは 07:29 版の −0.49 ドル（ガス代 1.31 ドル）。paper のプラスが 1 回出れば、審査なしでも関門を通る（残高が足りればデプロイされる）。
3. **fb_liq_benqi_avax（P157）**：機会 25 → 29、増えた 4 回も同じ借り手で同じ取り消し。errors は 238 / 715 → 258 / 819（増えた 104 回の 19%、前は 22%）。通貨の確認は前の回の依頼がまだ答え待ち。

## 答え待ちの列が詰まっていた（P158）
- 測定：調査の依頼の待ちが 78 件（05:43）→ 224 件（07:40）。1 回に 1〜3 件しか答えていない。224 件のうち 78 件は合わせて 2,495 呼び出しの軽い依頼だった。
- 直し：ログを読まない軽い依頼を先に全部答える。後の値は次の回の index.json で見る。ログの依頼 131 件の遅さは変わらない。

## 前回の直しの確認
- P156（last_skips）：効いた。送らなかった理由が 2 件残った。どちらも fb_peg_frxusd_eth：06:56 はガス代が受け取りを超えた（0.6715 対 0.6603 ドル）、07:11 は残高不足（要る 0.000851、ある 0.000636 ETH）。fb_redeem_base_6b29 は新しいプラスが無く、理由はまだ分からない。
- fb_auction_hai_op：46 → 774 回（07:29 版）。速い回に移ったので、デプロイ済みとみる（番地は未確認）。開いた競売 0、errors 0。

| 次に比べる値 | 06:51 版 | 07:44 版 |
|---|---|---|
| fb_peg_frxusd_eth の positive_verified | 13 | 16 |
| fb_peg_frxusd_v4_eth の機会 / プラス / 回 | なし | 34 / 0 / 83 |
| fb_keeper_liquidloans_pls の errors / 回 | なし | 43 / 76 |
| fb_redeem_base_6b29 の positive_verified | 2 | 2 |
| fb_liq_benqi_avax の errors / 回 | 238 / 715 | 258 / 819 |
| fb_liq_morpho_eth の opportunities（プラスは 0 のまま） | 690 | 809 |
| 調査の依頼の待ち（件） | 227 | 224 |

## 本番の送信
- fb_peg_frxusd_eth の非公開の口：通算 3 本出して、入った数 0・消えた数 3・取り消し 0（07:11）。損は 0。
- 07:20 ごろ、多くの単位に中継へつながらない errors が 1〜6 件ずつ出た（中継のコードが 07:16・07:20 に変わったので、再起動とみる。未確認）。

## deposit_needed（入金はオーナーだけ）
残高 0 ドル：fb_liq_aave3_linea・morpho_bera・morpho_flr・morpho_kaia・moola_celo、fb_keeper_enosys_flr。0.14 ドル：fb_liq_aave2v3_avax・benqi_avax。Ethereum は 0.000636 ETH（約 1 ドル）で、frxUSD の黒字の依頼を 06:33 と 07:11 に見送った。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth は回数を理由に止めない。増えた機会は、担保を売れないものがほとんど（sim_revert_swap が 726）。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。
- fb_keeper_rain_poly：今日 09:00 JST。fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。
- fb_keeper_ripcord（いちばん近いのは GOLD3x、あと 1.6% の値下がり）・usdn_eth・liquity2_eth・enosys_flr・fb_auction_hai_op：値下がり。fb_auction_folio_base：次の競売。fb_redeem_lai_bsc・zkusd_linea：安い売り物。fb_keeper_sovryn_rsk：protocol の再開。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*・fb_probe_flr_pending：変化なし。

## 1A に一番近い候補と足りないもの
fb_peg_frxusd_eth（デプロイ済み、プラス 16 回）：足りないのは Ethereum の残高と、ブロックに入ること（3 本出して 0）。

## 追記：Moola へのオーナーの返事
「確かめてから」。清算できると確かめてから送る、と受け取り、審査済みには載せない（live/requests/2026-12-23-moola-celo.md）。
