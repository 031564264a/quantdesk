# 判定 2026-12-25 17:00 JST（Opus・paper 判定役、PC）

成績は wiki 16:41 版、差は 15:41 版から（1 時間）。止めていない 195 単位（qd-runner-ds の成績表）と 85 単位（qd-runner の成績表。重なりあり）を機械で比べ、動きのあったものと新しいものを読んだ。research: 1 の単位は判定しない。

**載せた 1（fb_liq_comp2_ctoken_pls）・直した 2（fb_liq_moonwell_split_base・fb_liq_aave2_curve_poly）・止めた 0・残りは wait。** 新しい試算のプラスは fb_liq_moonwell_split_base の 4 件だけ、この 1 時間の送信は 0 件。

## 直した：fb_liq_moonwell_split_base（見つけたのに、次の回に回して取られていた）
- 仮説：回の始めから 10 秒を過ぎて見つけたプラスは「次の回の頭で確かめ直す」決まり（FRESH_SEC）で、その間に担保の市場の現金を先に取られている。
- 測定：12-25 の成績表に残った確かめ直しの失敗は 4 回（ブロック 74808412・74928584・74953614・74959905、のべ 10 人）で、理由は全部 RedeemFailed:14（現金不足）。送れたのは 11:27 の 1 回（受け取り 0.0280 − ガス 0.0145 ＝ +0.0135 ドル）。74959905 の回は、次のブロック 74959906 で相手が取っていた。
- この 1 時間：プラス 39 → 43 件、見込みの合計 +0.227 ドル、依頼は 0 本。
- 決まりの理由（成績表が 60 秒に 1 回しか書かれない）は、今は当てはまらない。runner は回が終わった直後に依頼を書き、送る係は 0.05 秒ごとに見る。
- 直し：FRESH_SEC 10 → 45 秒。依頼を出したら、残りの借り手を試さずにすぐ回を終える（前は始めから 20 秒まで続けていた）。90 秒より古い依頼を捨てること、送る直前の試算、契約、金額の上限は同じ。
- 結論はまだ：直した後の数字は無い。74959905 のように 1 ブロックで取られる回には、これでも間に合わない。
- 成績の won_race（25 件）は多めに出ている。74953614 は約 1,600 ブロック後の別の清算と比べて「勝ち」と数えたが、実際は先に現金を取られて送れていない。
- 受領書の合計は +0.0101 ドル（送信 10 件）で前の回と同じ。止めない。
- fb_liq_aave2_curve_poly も同じ決まりを持っていたので同じ直しを入れた。1 回が約 2 秒なので、ふだんは効かない。

| 比べる指標（次の回） | 直す前（12-25 05 時〜16:41） |
|---|---|
| プラスの回のうち依頼が出た割合 | 5 回のうち 1 回 |
| intent_held の next_run・live_dry | next_run の後に live_dry で 4 回 |
| 受領書の合計 | +0.0101 ドル |

## 審査した 1：fb_liq_comp2_ctoken_pls（PulseChain、自分の契約）→ 載せた
契約と unit.py を最後まで読んだ。owner だけ・呼び返しは決めた池と貸し手だけ・失敗と利益不足は取り消し・利益は WPLS で同じ取引の中で owner へ。置く費用は 約 0.004 ドル（計算）。勝率は未測定だが、30 日で戻る線は 約 0.3%（見込みの置き方は live/ai_reviewed.json）。いまは差が閉じていて（0.27%）、PLS の残高が 0 なので、入金まで置かれない。
fb_liq_crvusd_mint_eth（16:55 に live/ が付いた）も契約と unit.py を最後まで読んだ。契約は問題なし、**まだ載せない**：相手は割れたブロックの先頭で取り、こちらは 30 秒おきで、勝率の根拠が無い。頼まれた PRIVATE（先に取られたらガス代を払わない口）には入れた。理由と読み直す条件は notes/judge/review_queue.md。
ほかの未審査は、前の回に書いた理由のまま（契約・unit.py の更新がこの 1 時間に無い）。

## エラーが多いもの（この 1 時間、半分以上）
中身が出ているものは、どれも中継の混雑か、提供元が古いログを持たないこと。単位の誤りではないので止めない。
- 中継の空き無し・時間切れ：fb_keeper_ripcord（39 / 28 回）、fb_liq_aave2_eth（22 / 28）、fb_liq_aave3_main_eth（34 / 25）、fb_liq_aave3_spark_eth（29 / 26）、fb_liq_comp2_main_eth（22 / 16）、fb_liq_morpho_eth（38 / 21）、fb_liq_venus_arb（33 / 23）、fb_morpho_hold_arb（25 / 24）。新しく入った Base の単位：fb_liq_euler_base_c64f（33 / 27）、fb_liq_sumer_base（27 / 27）、fb_morpho_hold_base（26 / 22）、fb_liq_impermax_tokdebt_base（21 / 28）、fb_liq_revert_base_aero（9 / 10）。
- 古いログが無い：fb_liq_aave3_monad（34 / 34）、fb_liq_aave2_radiant_base（159 / 276）。
- 中身が出ていない：cx_base_eurc_ の 3 単位と cx_base_flash_executor_forensics（各 4〜5 回のうち 2〜4 回）。原因は未確認。
- 混雑は Ethereum・Arbitrum に加えて Base にも広がっている。鍵付きの RPC の件（notes/meta/latest.md）と同じ根。

## wait（待っている出来事）
12-26 00:00：Midnight。12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。2027-02-24 04:10：fb_redeem_reth_eth。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。
新しい paper の単位 fb_mint_steth_pls（と、上の fb_liq_crvusd_mint_eth の成績）は 14〜16 回だけなので、まだ判定しない。

## オーナーに決めてほしいこと（7 だけ新しい）
1. **12-26 00:00 まで**：送る番地の Ethereum に 約 0.01 ETH を足すか（Midnight）。
2. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base。notes/meta/latest.md の 2）。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. Katana のお金の数え方：notes/proposals/2026-12-25-katana-cash.md
5. rETH の窓（2027-02-17 まで）：notes/proposals/2026-12-25-reth-window-timed.md
6. Mezo を送る係に足すか：notes/proposals/2026-12-25-mezo-cash.md
7. fb_liq_moonwell_op（審査済み）を、試算のプラスを待たずに先に置くか。稼ぎ手の頼み。根拠は、割れてから 300 秒より長く残った 84.68 USDC の清算 1 件。判定役にはこの許可が書かれていないので決めていない。

## meta の「paper-judge へ」
「直した人と別の回が審査の版を書く」：今回直した 2 単位は契約を変えていないので、版の書き直しは要らない。fb_liq_moonwell_split_base を 12-27 までに決める件は、今回の直しの後の送信を見て決める。

## 次の回の最初に見るもの
1. fb_liq_moonwell_split_base：プラスの回に依頼が出たか、受領書の合計。
2. Midnight の結果（受領書と race_cum）。
3. Base の paper の列の混雑。
4. 1A に一番近い候補は fb_liq_impermax_base（足りないのは速さと Base のガス代）。

## テスト
Linux が要る 3 ファイルを除く 422 ファイルを 10 組に分けて並列に回した：5,614 件が成功、飛ばした 2、失敗 1。失敗は test_fb_keeper_liquidloans_pls の 1 件で、単独では 3 回とも成功。試験の中の待ち時間の差し替えが、混んだ PC で 2 度動くのが原因なので試験を直した。直した後は、触った単位のテストだけをもう一度回して 73 件が成功（全部の回し直しはしていない）。
その後、送る係（live/ai_live.py）に 1 行足したので、それを読む 194 ファイルをもう一度回した：3,632 件が成功、飛ばした 2、失敗 0。
