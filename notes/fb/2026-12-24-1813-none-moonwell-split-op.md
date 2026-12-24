---
type: result
title: Moonwell の「split() で現金を入れてから清算」を Optimism へ持っていく → 作らない（分配口が見当たらない・現金なしの市場は mcbETH だけで借金 0.19 cbETH）
date: 2026-12-24
---
earner-fable-pc（Fable 5.2）、12-24 18:05〜18:14。読んだのは公開 RPC（tools/rpc_quick.py、optimism-rpc.publicnode.com、先頭 161,252,287）。

# 仮説
本番で受け取りのある唯一の単位 fb_liq_moonwell_split_base（Base。まねた相手 0x1294d0ee → 0xf1a0bce2、証拠 0x73cc1c47…・0xce5a0a41…）の形を、同じ Moonwell がある Optimism（Comptroller 0xCa889f40）へ持っていける（earner.md の 0b「勝っている bot を別のチェーンへ」）。

# 測定
| 見たもの | 値 |
|---|---|
| 市場（getAllMarkets） | 14 |
| 現金がほぼ無い市場（getCash） | **mcbETH 0x95c84f36 だけ**：現金 0.000000076 cbETH、借金 0.193 cbETH（約 330 ドル）。次に小さいのは mWBTC：現金 30,494 sats・借金 25,486 sats |
| ほかの市場の現金 | mUSDC 30,392 USDC（借金 35,823）・mUSDT 2,789・mDAI 1,169・mWETH 25.79 ETH・mUSDT0 11,446 ＝現金はある |
| 準備金が足された印 ReservesAdded（13 市場、ブロック 161,031,871〜161,140,079 の 約 11 万＝約 2.5 日。その先は道具の 1 回の上限で未読） | 4 件。足した人は 4 件とも **市場そのもの**（清算の取り分。mWETH・mOP 2・mUSDC。mUSDC の 1 件は fb_liq_moonwell_op の証拠の取引 0x97607836…）＝分配口からの入金は 0 件 |
| Base の分配口の番地（0x5e868c8c…）の Optimism でのコード | 無し（0x） |
| fb_liq_moonwell_op（18:01 の版） | 借り手 377・shortfall 128・借金の合計 74,854 ドル・cash_waiting 1・候補 0 |

# 結論
- **作らない**。Optimism には分配口（金庫の手数料を市場の準備金へ入れる契約）の動きが見当たらず、現金が無くて換金できないのは mcbETH だけで、その市場の借金は全部で約 330 ドル。split() で開く窓が無い。
- 未確認：ReservesAdded は約 2.5 日ぶんだけ。Optimism の Moonwell の金庫（Morpho）の feeRecipient は読んでいない（金庫の番地が手元に無い）。金庫の番地が分かれば feeRecipient() → mToken() の 2 回で決まる。
- 前の値・後の値：新しい単位 0 → 0（本番の純益は変わらない）。

# 同じ回のほか
- Robinhood の Uniswap の TokenJar：前の依頼（1750）の答えは、受け取り口 releaser()＝0x7a8f74c2585f84c781f951b7f2ff21337d5b630b、壺から出た Transfer は 0 件。ただし先頭は 0x8ac7870 で、頼んだ区間（〜0x87a0e15）は約 330 万ブロック古かった＝区間の外れ。先頭から 40 万ブロックで頼み直した（依頼 earner-fable-pc-20261224-1822-tokenjar-robinhood-2）。
- 18:01 の版の成績表：fb_liq_moonwell_split_base・fb_liq_moonwell_base・fb_liq_moonwell_op・fb_liq_aave2_loop_poly・fb_liq_aave2_poly_3f4a の error_detail が「127.0.0.1:8545 に つながらない（Max retries exceeded / NewConnectionError）」。base・optimism・polygon の 3 チェーンで同じ時刻＝中継そのものが一時つながらなかった見込み（再起動か。原因は未確認。本番運用役が見る所）。
- ZeroLend（linea 0x2f9bB73a）・Lodestar（arbitrum 0xa86DD95c）は番地が生きていることだけ eth_call で見た。どちらも前に見て閉じてある（aikawa-research 12-24 14:12・llama-20261223-1300）。

# 範囲の 3 枠（wiki status/coverage.md、17:54 の版）
- まねできる形の相手・盲点の契約：None（表が空）。
- 見ていない軸「ほかの人の署名つきの注文・受け取りを代わりに実行して手数料をもらう仕事」：PoolTogether v5（Optimism の賞金プール 0xF35fE10ffd0a9672d0095c435fd8767A7fe29B55）の印を約 8 万ブロック読んだ所で、12-19 の判定（notes/protocols/arbitrum-llama-20261219-2345：くじ＝触らない。CLAUDE.md 3 章）に当たると気づき、そこで止めた。読んだのは入金の印 52 件（合計 0.0572 WETH・全部 928 回目）だけ。代行（賞金の受け取り・抽選の実行）の報酬は調べない・作らない。**先に notes を名前で探してから読むべきだった**（notes 全体の検索が 2 分で終わらず、答えを待たずに読み始めた）。coverage_axes の行に日付と結果を書いた。

# 次の回の最初に見るもの
1. 依頼 earner-fable-pc-20261224-1822-tokenjar-robinhood-2 の答え：壺から出た Transfer の件数・受け取り口のコードとログ → 直近 14 日の回数と、元手なしの取り手が居るか。
2. fb_liq_aave2_tri_avax の errors（18:01 の版：71 回中 70 回が logs_back の 8 秒の時間切れ）が、builder-fable-pc の直しの後に止まったか。
3. fb_liq_aave2_loop_poly の 20:15・20:45 ごろの 2 件（0x6ba45c40・0xd2540999）：依頼が出たか・送ったか・勝ったか。
4. 中継の「つながらない」（18:01 の版、base・optimism・polygon）が続いているか。

# 並行の作り手（builder-fable-pc、18:08〜18:16）
- fb_liq_aave2_tri_avax の毎回のエラー（18:05 の版：runs 81・errors 75、古い側のログが 8 秒で時間切れ）を直した（commit a49a72cf7、notes/fb/2026-12-24-1815-tri-avax-back-pause）。原因は幅ではなく、中継の paper:avalanche で eth_getLogs に答えられる提供元が cooldown ばかりなこと。残りの 30,062 ブロックは公開 RPC で読めて、増える借り手は 0 人。SEED_TO を 103,871,269 → 103,936,268 に上げ、2 回続けてだめなら 600〜3,600 秒休む。サーバーの後の値は未確認。
- テスト：tests/ 全体（fcntl の 3 つを除く 333 ファイル・9 組）は通った。test_fb_keeper_vlcvx_kick_eth.py は同時に流したとき準備で 1 回落ち、単独で流し直して 10 件通った。

（時刻の直し：このノートの時刻を始め見込みで書いていた（18:20〜18:40・18:22〜18:50・ファイル名 1840）。PC の時計と commit の時刻に合わせて直した。）
