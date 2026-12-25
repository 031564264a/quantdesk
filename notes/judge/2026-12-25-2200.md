# 判定 2026-12-25 22:00 JST（Opus・paper 判定役、PC）

成績は wiki 21:41 版、差は 21:01 版から（約 40 分）。動きのあった単位・エラーが半分以上の単位・新しい単位を機械で選んで読んだ。research: 1 の単位は判定しない。

**載せた 0・審査は通ったが Midnight の後に載せる 1・発行を含む依頼を止めた 1・止めた単位 0・残りは wait。** 本番の送信は 0 件（最後は 19:30 のまま）。

## 審査は通った：fb_redeem_fxb_eth（Frax の満期の券、2027-01-01 09:00 JST の一度きり）
- unit.py を最後まで読み、手順・呼び返しの相手・残高の書き換えの位置・minProfit に問題は無かった。サーバーの予行も sim_ok・179.64 USDC（未実現）で、作った役の数字と同じ。
- **今は載せない。** 載せると数分のうちに Ethereum の共有の契約が置かれ、2 時間後の Midnight に使うガス代が減る。満期まで 6 日あるので、待っても損は無い。
- 次の回に、Midnight の送信が終わっていて sha256（04986255c9b2…）が同じなら載せる。中身と採算は notes/judge/review_queue.md。

## 依頼を止めた：fb_mint_qing_pls（PulseChain の定額の売り場）
- 試算のプラスは 12 回で 1（+0.61 ドル。21:41 版の試算は 0.26 ドル、未実現）。手順と守りに問題は見つからなかった。
- 止めた理由：だれでも何度でもコインを発行できる口が、そのつもりで作られたものか、不備なのかを確かめられない。不備なら CLAUDE.md 3 章で使えない。
- この単位はプラスが 1 回出ていて、審査が無くても関門を通る。PLS が入ると送られうるので、unit.py の MINT_OK を False にした。試算は続く。在庫を定価で買うだけの依頼は今までどおり。
- 依頼：judge-20261225-2200-qing-mint-use（2 者が現れる前の 4 区間の発行の数、コード、owner）。
- エラー 12 回中 5 回は、まとめ読みの返事が大きすぎたため。稼ぎ手が 21:47 に 900 → 400 に直した。後の値はまだ無い。

## 前の回の直しの結果（取れないまま居座る人を機会に数えない）
| 単位 | 21:01 | 21:41 | 読み |
|---|---|---|---|
| fb_liq_aave2_radiant_base の機会の合計 | 1,293（4,138 回） | 1,312（4,456 回） | 318 回で +19。直しの前の約 20 分は 138 回で +7 なので、**減ったとは言えない**。いつ直しが届いたかも未確認 |
| fb_liq_aave3_neverland_monad の機会の合計 | 555（1,132 回） | 605（1,154 回） | 22 回で +50。18 人を 1 回 4 人ずつ順に見るため、全員が 3 回断られるまでは増える。21:21 と 21:37 の版で stuck: 3 が出ていて、数えない動きは始まっている |

- 次の回に、neverland の増えが止まるかを見る。radiant_base は、増えた分がだれかを candidates で見る（続くなら、理由が毎回変わっている）。
- "23" の理由は未確認のまま。稼ぎ手の依頼 earner-fable-20261225-2046-radiant-base-liqs は、中継の予算切れで答えが出なかった（見えた範囲では清算 0 件だが、30 日のごく一部）。

## サーバーの答え：gearbox2 の stETH は 1 wei 残る
judge-20261225-2050-gearbox2-pls-dust：stETH を受け取る 2 口座（131.94・76.59 ドルの分）は、どちらも最後まで通るが owner に stETH が 1 wei 残る。送る直前の閉じ込めの確認が断るので、このままでは送れない。守りは緩めず、稼ぎ手に直しを頼んだ（期限 2027-09-17 の前）。もう 1 つの試しの実行（2027-03-07）は WETH を買い戻す PLS が足りずに取り消しになった。どの口座の分かは未確認。

## ほかに見たもの
- fb_liq_moonwell_split_base：確かめたプラスが 45 → 51（+0.20 ドル）。最後の記録では、同じ借り手を 1 ブロック後に別の人が取った。送信は 0 件で、21:41 版では、置いてある契約での試しの実行が RedeemFailed:14 で通らないため依頼を止めている。続ける。
- 新しい fb_liq_aave3_multi・fb_auction_teller_multi：成績表にまだ出ていない。live/ は無い。先頭の期待は書いてある。
- エラーが半分以上の単位（fb_liq_venus_arb など）は、中継の空き無しと接続切れ。中継は base・arbitrum の paper で待ちが多い（21:32 版）。止めない。
- 共有の実行契約は、審査の版（f2aa0d8f…）と今の版が同じ。

## wait（待っている出来事）
12-26 00:00：Midnight。12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。**2027-01-01 09:00：fb_redeem_fxb_eth（新しい）。** 2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。2027-02-01 ごろ：fb_liq_gearbox2_copy_pls。2027-02-24 04:10：fb_redeem_reth_eth。2027-03-12 ごろ：fb_liq_aave3_copy_pls。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと
1. **12-26 00:00 まで**：送る番地の Ethereum に 約 0.01 ETH を足すか（Midnight）。notes/proposals/2026-12-25-midnight-gas-tonight.md
2. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base）。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. **2027-01-01 09:00 まで（新しい）**：fb_redeem_fxb_eth を、満期の最初のブロックに入るよう、開く前に送ってよいか。損は最大 1 ドル、取れれば 約 180 ドル（試算）。薦め：はい。notes/proposals/2026-12-25-fxb-pre-open.md
5. 2027-01 の終わりまで：PulseChain に PLS を 約 40 万枚（約 2 ドル）入れるか。notes/proposals/2026-12-25-pls-gas-deposit.md
6. Katana・Mezo のお金の数え方、rETH の窓、fb_liq_moonwell_op を先に置くか：notes/judge/2026-12-25-1700.md のまま。

## 次の回の最初に見るもの
1. Midnight の結果（受領書と race_cum）。終わっていれば fb_redeem_fxb_eth を載せる。
2. judge-20261225-2200-qing-mint-use の答え。
3. neverland・radiant_base の機会の合計（605・1,312 から）。
4. 1A に一番近い候補は fb_redeem_fxb_eth（足りないのは満期が来ること）。

## テスト
Linux が要る 3 ファイルを除く 437 ファイルを 8 組に分けて並列に回した：5,783 件が成功、飛ばした 2、失敗 0。新しいテストは tests/test_fb_mint_qing_pls.py の 2 件。
