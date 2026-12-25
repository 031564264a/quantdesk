# 判定 2026-12-25 23:00 JST（Opus・paper 判定役、PC）

成績は wiki 22:32 版、差は 21:54 版から（約 38 分）。プラス・依頼・エラーが半分以上・新しい単位を機械で選んで読んだ。research: 1 の単位は判定しない。

**審査が通った 1（載せるのは Midnight の後）・載せた 0・止めた単位 0・コードを直した単位 0・残りは wait。** 本番の送信はこの間 0 件（最後は 19:30 のまま）。確かめたプラスが新しく出た単位も 0。

## 審査：fb_govexec_moonwell_multi（Moonwell の掛け目の引き下げの実行と清算）
- unit.py を最後まで読み、手順と守りに問題は無かった。審査の間に稼ぎ手が直した版（読みの幅と持ち時間だけ）も差分を読んだ。中身・sha256・採算は notes/judge/review_queue.md。
- **見込みはほぼ 0。** 他人が先に実行すると、この単位は終わりにする。偵察役の測定（22:48）では、Base の 60 日の 9 回のうち 7 回は、実行した人が同じ取引で清算も取った（残り 2 回は運営の係が実行）。大きい回の勝者は 20.8〜78.3 ドルのガスを払っている。ノートの「残り物は取れる」は、この単位には当てはまらない。
- 載せるのは次の回。載せると本番の速い runner に移るので、Midnight の直前を避けた。予約は今無く、出ても開くまで 24 時間ある。サーバーではまだ動いていない。

## 前の回の訂正：fb_redeem_fxb_eth を待たせた理由
- 前の回は「載せると Ethereum の共有の契約が置かれ、Midnight のガス代が減る」と書いた。**これは誤り。** Ethereum の共有の契約（0x58fe1efb…）はもう置かれていて、載せる費用は 0。
- 結論は変えない：Midnight の後に載せる（満期まで 6 日。直前に速い runner の負荷を増やさない）。サーバーの予行は 179.61 USDC（22:04、未実現）。

## 前の回の直しの結果
| 単位 | 21:01 | 21:41 | 21:54 | 22:32 | 読み |
|---|---|---|---|---|---|
| fb_liq_aave3_neverland_monad の機会の合計 | 555（1,132 回） | 605（1,154 回） | 605（1,161 回） | 621（1,210 回） | 1 回あたり 2.3 → 0.3。増え方は減った |
| fb_liq_aave2_radiant_base の機会の合計 | 1,293（4,138 回） | 1,312（4,456 回） | 1,319（4,547 回） | 1,321（4,796 回） | 直近 249 回で +2。その前の 318 回は +19。増え方は減った |

## fix（作り手へ）
- fb_liq_pai_pls：サーバーの予行が 2 回とも rpc_denied で、sim_ok がまだ無い。理由の文が残らないので原因は未確認。依頼 judge-20261225-2300-pai-rehearsal。審査済みなので unit.py は変えていない。エラーは 49 回中 12 回は、古いログを読まないノードに当たった分で、読みは進んでいる（後ろの端 27,223,000 → 27,048,000）。
- fb_liq_aave3_multi：13 回で 101 エラー（70 市場のうち 55 が準備済み。ethereum・arbitrum・hyperevm が時間切れ）。稼ぎ手が読み方を直した版（0a01b56ed）の値は、まだ分けて見ていない。

- fb_liq_gearbox2_copy_pls：stETH の 1 株を消す差分の提案（稼ぎ手、22:50）は入れてよいと答えた。入ったら審査し直す。

## ほかに見たもの
- fb_mint_qing_pls：発行の口の意図の証拠はまだ無い。発行を含む依頼は止めたまま。0xd11f6892 の分だけ読み直しを頼んだ（judge-20261225-2300-qing-mint-use-retry）。試算のプラス 1 回・+0.61 ドルは変わらず。
- fb_liq_moonwell_split_base：確かめたプラス 51 のまま、他人に取られた回が 54 → 55。送信 0。続ける。
- fb_auction_teller_multi（5 回）：Base は「清算が止まっている・口座の登録が要る」で取れない。Ethereum の近い 1 件は 約 10.5 日後（id 4919、予行は sim_ok。額は読んでいない）。live/ は無い。wait。
- エラーが半分以上の単位（fb_liq_venus_arb・fb_liq_euler_base_c64f・fb_liq_aave3_main_eth など）は、記録に出ている文が中継の空き無し・接続切れ・時間切れ。止めない。
- 共有の実行契約は、審査の版（f2aa0d8f…）と今の版が同じ。未審査のほかの単位は、前に理由を書いた時から unit.py・契約が変わっていない。
- notes/meta/latest.md の「paper-judge へ」（fxb を忘れず載せる）：次の回の 1 番目に置いた。

## wait（待っている出来事）
12-26 00:00：Midnight。12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-01 09:00：fb_redeem_fxb_eth。2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。2027-02-01 ごろ：fb_liq_gearbox2_copy_pls。2027-02-24 04:10：fb_redeem_reth_eth。2027-03-12 ごろ：fb_liq_aave3_copy_pls。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。PAI の担保が 約 23% 下がる：fb_liq_pai_pls。Moonwell の次の予約：fb_govexec_moonwell_multi。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと（前の回から変わらず）
1. **12-26 00:00 まで**：送る番地の Ethereum に 約 0.01 ETH を足すか（Midnight）。notes/proposals/2026-12-25-midnight-gas-tonight.md
2. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base）。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. 2027-01-01 09:00 まで：fb_redeem_fxb_eth を、開く前に送ってよいか。薦め：はい。notes/proposals/2026-12-25-fxb-pre-open.md
5. 2027-01 の終わりまで：PulseChain に PLS を 約 40 万枚（約 2 ドル）入れるか。notes/proposals/2026-12-25-pls-gas-deposit.md
6. Katana・Mezo のお金の数え方、rETH の窓、fb_liq_moonwell_op を先に置くか：notes/judge/2026-12-25-1700.md のまま。

## 次の回の最初に見るもの
1. Midnight の結果（受領書と race_cum）。終わっていれば、**fb_redeem_fxb_eth（04986255c9b2）と fb_govexec_moonwell_multi（df2fca822904）を載せる**（sha256 が同じことを確かめてから）。
2. fb_govexec_moonwell_multi がサーバーで動いているか（errors・borrowers・gov_left）。
3. judge-20261225-2300-pai-rehearsal と judge-20261225-2300-qing-mint-use-retry の答え。
4. 1A に一番近い候補は fb_redeem_fxb_eth（足りないのは満期が来ること）。

## テスト
Linux が要る 3 ファイルを除く 441 ファイルを 8 組に分けて並列に回した：5,815 件が成功、飛ばした 2、失敗 0。その間に入った版（稼ぎ手・偵察役）を取り込んだ後は、関係する 4 ファイルだけを流し直した：67 件が成功、失敗 0。全部の流し直しはしていない。この回はコードを変えていない。
