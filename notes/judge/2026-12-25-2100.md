# 判定 2026-12-25 21:00 JST（Opus・paper 判定役、PC）

成績は wiki 21:01 版、差は 19:46 版から（約 1 時間 15 分）。動きのあった単位・エラーが半分以上の単位・新しい単位を機械で選んで読んだ。research: 1 の単位は判定しない。

**載せた 1・直した 3・止めた 1・残りは wait。** 新しい試算のプラスは 0、本番の送信も 0 件（最後は 19:30 のまま）。

## 載せた：fb_liq_gearbox2_copy_pls（PulseChain の写しの Gearbox v2、利息で割れる 20 口座の清算）
- unit.py を最初から最後まで読んだ。確かめた中身と採算は live/ai_reviewed.json。サーバーは 21:02 に「deposit_needed（PLS の残高 0）」と出した＝関門は通り、入金待ち。
- サーバーの予行（時刻だけ割れた後まで進めた eth_call。取引は送っていない）は 4 口座とも最後まで通った：14.33・0.48・131.94・76.59 ドル（未実現）。作った役の数字と合う。最初の口座が割れるのは 2027-02-01 ごろ。
- 残る注意：WETH の市場の口座は stETH を受け取る。stETH は送ると 1 wei ずれることがあり、端数が owner に残ると、送る直前の閉じ込めの確認が断る（損は無いが送れない）。サーバーに依頼した：judge-20261225-2050-gearbox2-pls-dust（21:07 の時点で答えはまだ）。最初の口座は stETH を受け取らない見込み。

## 直した：取れないまま居座る人を機会に数えない（fb_liq_aave2_radiant_base・fb_liq_aave3_neverland_monad・fb_liq_aave3_megaeth）
- 仮説：同じ理由だけで断られ続ける人は、本当の機会ではない。数えるのをやめても、取れる機会は減らない。
- 測定（前）：
  - radiant_base：1 人（借金 1.42 ドル）が、池に "23" で断られ続けている。機会の合計 1,293・プラス 0。Base の警報が出しっぱなしだった（meta の P234）。
  - neverland_monad：4 人が毎回数えられ、機会の合計 555・プラス 0。前の回の依頼の答え：担保は「Locked AUSD」（lcoAUSD）、総量 約 19.6 万枚。清算の閾値 0.01%・ボーナス 0.01%・貸せる割合 0。単位が見る 2 つの工場に売り場が無い。＝前の回の推測どおり、取り逃しではない。
- 直し：理由が 1 つだけで 3 回続いた人は機会に数えず、試算の順を最後にする。対象は「清算そのものが断られる」と「担保の売り場が 1 つも無い」だけ。売り場の値段が理由の取り消しと、理由が混ざる回は、今までどおり数える。
- 稼ぎ手の提案（notes/proposals/2026-12-25-radiant-base-stuck-23.md）との違い：提案は、断られた人を全員 30 分休ませる。それだと、値下がりの時に池が一時停止して解けた場合、大きい人まで最長 30 分見ない。休むのは借金 10 ドル未満の人だけにし、ほかは毎回試算を続ける。
- megaeth は、同じ部品を使っているので一緒に直した（設定以外は同じ、とテストが決めている）。手順（run_data）・呼ぶ先・minProfit は同じ。審査の版は 3 つとも書き直した。
- 後の値：まだ無い（21:01 の成績は直しが届く前とみられる）。次の回に、機会の合計が 1,293・555 からほとんど増えないかを見る。
- "23" の本当の理由は未確認。稼ぎ手の依頼 earner-fable-20261225-2046-radiant-base-liqs の答えで、最近だれかの清算が通っていたら、単位の清算の呼び方を直す。

## 止めた：ds_bridged_lag_measure（meta の頼み）
1,521 回で、eth_call で確かめたプラスは 0。数えていた 1,005 件・7,769 ドルは、1 つの池の価格と DefiLlama の価格の差を利益とみなした値で、反対側で売る場所を確かめていない。値段の読みは 12-15 に直っているが、測っているものが取引にならない。

## ほかに見たもの
- fb_liq_silo1_all_arb・fb_liq_silo1_op（20:41 に稼ぎ手が直した）：差を読んだ。問題なし。silo1_all_arb の審査の版は契約なので、書き直しは要らない。機会の増えは、20:41 までの 296 回で 888、その後の 357 回で 54。
- live の liq_morpho_base（20:13 の直し）：差を読んだ。結果待ちの額を 1 日の上限に数える・読めない帳簿では止まる・値段が無ければ送らない、の 3 つで、守りは強くなっている。
- エラーが半分以上の単位は前の回とほぼ同じ顔ぶれで、多くは中継の空き無しと時間切れ。新しい原因は見つけていない。止めない。
- 共有の実行契約は、審査の版（f2aa0d8f…）と今の版が同じ。
- 未審査のうち、契約か unit.py が変わったのは fb_liq_gearbox2_copy_pls と fb_liq_silo1_op だけ。silo1_op は機会の数え方だけの変更なので、前の理由のまま載せない。

## wait（待っている出来事）
12-26 00:00：Midnight。12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。**2027-02-01 ごろ：fb_liq_gearbox2_copy_pls（新しい）。** 2027-02-24 04:10：fb_redeem_reth_eth。2027-03-12 ごろ：fb_liq_aave3_copy_pls。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと
1. **12-26 00:00 まで**：送る番地の Ethereum に 約 0.01 ETH を足すか（Midnight）。notes/proposals/2026-12-25-midnight-gas-tonight.md
2. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base）。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. 2027-01 の終わりまで：PulseChain に PLS を 約 40 万枚（約 2 ドル）入れるか。今回の単位も同じ入金を使う。notes/proposals/2026-12-25-pls-gas-deposit.md
5. Katana・Mezo のお金の数え方、rETH の窓、fb_liq_moonwell_op を先に置くか：notes/judge/2026-12-25-1700.md のまま。

## 次の回の最初に見るもの
1. Midnight の結果（受領書と race_cum）。
2. 依頼の答え 2 つ：judge-20261225-2050-gearbox2-pls-dust（owner への stETH の残り）、earner-fable-20261225-2046-radiant-base-liqs。
3. radiant_base・neverland の機会の合計（1,293・555 から）と、candidates の stuck。
4. 1A に一番近い候補は fb_liq_impermax_base（足りないのは速さと Base のガス代）。

## テスト
Linux が要る 3 ファイルを除く 432 ファイルを 6 組に分けて並列に回した：5,715 件が成功、飛ばした 2、失敗 0。新しいテストは tests/test_stuck_not_counted_1225.py（21 件）。
