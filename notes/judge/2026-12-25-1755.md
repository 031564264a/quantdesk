# 判定 2026-12-25 17:55 JST（Opus・paper 判定役、PC）

成績は wiki 17:39 版（一部は 17:46 版）、差は 16:38 版から（1 時間）。動きのあった単位・エラーが半分以上の単位・新しい単位を機械で選んで読んだ。research: 1 の単位は判定しない。

**載せた 1（fb_liq_aave3_copy_pls）・直した 4（fb_liq_moonwell_split_base・fb_liq_comp2_ctoken_pls・fb_liq_aave3_neverland_monad・fb_liq_euler_eth）・止めた 0・残りは wait。** この 1 時間の新しい試算のプラスは 2 件（下の 2 単位に 1 件ずつ）、送信は 0 件。本番の現金の合計は −17.465 ドル（17:40 版、前の meta と同じ）。

## 直した 1：fb_liq_moonwell_split_base（依頼は出たが、32 秒遅かった）
- 前の回の直し（10 → 45 秒）は効いた：プラスが 1 件出て（ブロック 74986904、見込み 0.0336 ドル）、同じ回で依頼が出た（17:36）。ただし送る直前の試算で取り消し（RedeemFailed:14、担保の現金不足）になり、送っていない。ガス代の損は 0。
- 測定：単位の 1 回は 32.6 秒（送る係の記録 step_ms 32,554）。相手は次のブロック 74986905 で取っていた。
- 見つけた誤り：単位の中の最後の確かめ（live_dry）が、回の始めのブロックに固定されたまま動いていた。だから 32 秒前の状態で「通る」と答えた（成績表の live_dry は ok）。
- 直し：(1) live_dry だけは最新のブロックで確かめる。(2) 試算は額の大きい順に全部の道を 1 巡し、通る形があって 2 秒を過ぎていたら小さい額は試さない（1 つの借り方につき最大 32 回 → 8 回）。(3) 見つけるまでの秒数を found_log に残す（読み取りと試算のどちらが遅いかは、まだ分かっていない）。契約・送る下限・金額の上限は同じ。
- 結論はまだ：直した後の数字は無い。1 ブロック（0.2 秒）で取られる回には、これでも間に合わない。直近に読めた 2 件（74959905・74986904）はどちらも次のブロックで取られている。
- 成績の won_race（26 件）には、この 2 件も「勝ち」で入っている。実際は送れていないので、勝率の根拠に使わない。

| 比べる指標（次の回から） | 直す前 |
|---|---|
| found_log の before_sec・sim_sec | 無し（1 回の合計 32.6 秒だけ） |
| 依頼が出た後、送る直前の試算で取り消された数 | 1 本のうち 1 本（前の直しの後） |
| 受領書の合計 | +0.0101 ドル（送信 10 件。前の回の値、新しい送信なし） |

## 直した 2：fb_liq_comp2_ctoken_pls（相手の記録の読み取りの失敗）
- 測定：40 回のうちエラー 14。成績表に出ている中身は「invalid block range params」で、ログを答える提供元の先頭の遅れと読んだ（遅れそのものは測っていない）。依頼を決めた後の読み取りなので、依頼は止まっていなかった。
- 直し：断られたら 3 つ手前まで読み直す。最後まで読めなかった回は「開いていた」印を消さない（消すと、先に出せていた回を負けと数える）。
- 次に見る数字：errors ÷ runs（前 14 ÷ 40）。
- 成績の opportunities 1・race_lost 1 は、差が開いて試算したが値段が先に上がっていた 1 回。いまは差が閉じている（−5.75%）。
- fb_mint_steth_pls も同じ理由の失敗があるが、29 回のうち 2 回なので触っていない。

## 審査した 1：fb_liq_aave3_copy_pls（PulseChain、共有の契約）→ 載せた
unit.py を最後まで読んだ。呼ぶ先は固定、呼び返しは Balancer の写しだけ、利益は WPLS で同じ取引の中で owner へ、minProfit はガス代の 1.5 倍以上（試算の利益は超えない）。サーバーの予行も通った（利益 5,879,466 PLS ＝ 29.88 ドル、ガス 912 PLS、割れるまで 77.45 日）。作り手が未確認としていた「中継が時刻の上書きに答えるか」は、答える（clock が time_override）。
採算：置く費用は 約 0.008 ドル（見積もり）、1 回 29.88 ドル。勝率 約 0.03% で戻る。勝率は未測定。PLS の残高が 0 なので、入金まで置かれない。
ほかの未審査 37 単位は、前の回までに書いた理由のまま（この 1 時間に契約か unit.py が変わったのは、上で直した fb_liq_moonwell_split_base だけ）。

## 稼ぎ手の提案を入れた 2（審査済みの単位。版も書き直した）
- fb_liq_aave3_neverland_monad：借り手 417 人の一覧を足した。見えている借金は 20.5% → 99.8% になる見込み（作り手の測定、判定役は数え直していない。一覧の重なり無し・40 桁は確かめた）。清算の手順は同じ。提案の数字では、健全度 1.011 の 96 万ドルの人が見えるようになる。次に見る数字：borrowers 100 → 417 以上、debt_total_usd 876,159 → 約 420 万、1 回の秒数（いま 7.69）。Monad のガス代の残高は 0。
- fb_liq_euler_eth：売ると赤字の担保（pmUSD）だけの人を機会に数えない。機会 1,741・プラス 0 は取り逃しではなく、不良債権 1 人を 30 秒ごとに数えたものという提案者の測定による（362.79 USDC 払って 約 96 ドルの受け取り）。次に見る数字：fail_by_kind の collateral_unsellable と、opportunities の増え方。
- pmUSD の値段が戻ったら、BAD_COLLATERAL から外す。
- 根拠：notes/proposals/2026-12-25-neverland-monad-seed.md・2026-12-25-euler-eth-pmusd-bad-debt.md

## meta の「paper-judge へ」：fb_redeem_reth_eth
プラス 1 件（ブロック 26706054、見込み 11.4 ドル）は相手に先に取られた。本番の契約は 17:03 に置かれた（0x4c2777e8…）。その後の新しい機会は 0 で、依頼まで行くかはまだ見られていない。置いた後に status/ai_live.json の表から名前が消えるのは仕様（置いた回だけ出る）。

## エラーが多いもの（この 1 時間、エラーの数が回数の半分以上）
止めない。読めた中身は、中継の空き無し・時間切れか、提供元が古いログを持たないこと。
- Ethereum・Arbitrum：fb_liq_aave2_eth、fb_liq_aave3_main_eth、fb_liq_aave3_spark_eth、fb_liq_comp2_main_eth、fb_liq_morpho_eth、fb_liq_aave4_weeth_eth、fb_liq_aave4_ethena_eth、fb_keeper_ripcord、fb_liq_venus_arb、fb_morpho_hold_arb。
- Base：fb_liq_euler_base_c64f、fb_liq_sumer_base、fb_liq_impermax_tokdebt_base、fb_liq_revert_base_aero、fb_svr_morpho_base、fb_morpho_hold_base、fb_liq_aave2_radiant_base（129 / 239）。
- ほか：fb_liq_aave3_monad（古いブロックの中身が無い）、fb_liq_layerbank_robinhood（空き無し）。
- 前の回に「中身が出ていない」とした cx_base_ の単位は、読めた 4 つとも 4 秒の時間切れだった（中継の混雑）。
- 中身まで読んだのは fb_liq_aave3_main_eth・fb_liq_aave2_radiant_base・fb_liq_aave3_monad・fb_liq_layerbank_robinhood と cx_base_ の 4 つ。ほかは前の回と同じ単位か、数だけを見た。

## wait（待っている出来事）
12-26 00:00：Midnight。12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。2027-02-24 04:10：fb_redeem_reth_eth（その前にも単発で出る）。2027-03-12 ごろ：fb_liq_aave3_copy_pls。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと（前の回から増えたものは無し）
1. **12-26 00:00 まで**：送る番地の Ethereum に 約 0.01 ETH を足すか（Midnight）。notes/proposals/2026-12-25-midnight-gas-tonight.md
2. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base）。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. 急がない：PulseChain に PLS を 約 40 万枚（約 2 ドル）入れるか。待っている 5 単位は、これで全部審査済みになった。notes/proposals/2026-12-25-pls-gas-deposit.md
5. Katana・Mezo のお金の数え方、rETH の窓、fb_liq_moonwell_op を先に置くか：前の回（notes/judge/2026-12-25-1700.md）のまま。

## 次の回の最初に見るもの
1. Midnight の結果（受領書と race_cum）。
2. fb_liq_moonwell_split_base の found_log。12-27 までに続けるかを決める。
3. fb_liq_comp2_ctoken_pls の errors ÷ runs。
4. 1A に一番近い候補は fb_liq_impermax_base（足りないのは速さと Base のガス代）。

## テスト
Linux が要る 3 ファイルを除く 426 ファイルを 10 組に分けて並列に回した：5,660 件が成功、飛ばした 2、失敗 0（この版の unit.py・審査の記録を入れた後。ノートはその後に仕上げた）。
その後、提案の 2 単位を入れて、関係する試験を回した：1,842 件が成功、飛ばした 2、失敗 1。失敗は「megaeth と neverland は設定だけが違う」を守る試験で、借り手の一覧を比べる範囲から外して直した。直した後は、2 単位に関係する 145 件をもう一度回して全部成功（全部の回し直しはしていない）。
