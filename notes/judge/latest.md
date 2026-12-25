# 判定 2026-12-25 16:10 JST（Opus・paper 判定役、PC）

成績は wiki 15:43 版、差は 14:43 版から（1 時間）。止めていない 190 単位を見た。research: 1 の単位は判定しない。

**載せた 1（fb_keeper_thusd_eth）・直した 0・止めた 0・残りは wait。** この 1 時間、新しい試算のプラス（positive_verified）も送信も 0 件。

## 前の回の直しは効いた（借り手の枠があふれると、借金のある人から捨てていた）
| 単位 | 見えている借金：直す前（14:42） | 直した後（15:43） |
|---|---|---|
| fb_liq_hypurrfi_hyperevm | 534,854 ドル | 1,618,573 ドル（枠があふれる前の 09:54 は 1,033,981 ドル） |
| fb_liq_aavefork_sake_soneium | 60,627 ドル | 67,463 ドル |

前の回の仮説どおり。値段の動きの分は分けていないが、hypurrfi の 3 倍は値動きでは説明できない。sake はさかのぼりの途中。

## 審査した 5 単位
| 単位 | 結果 | 理由 |
|---|---|---|
| fb_keeper_thusd_eth | 載せた | Ethereum の共有の契約に手順を渡すだけで、追加の費用 0。公開の口に出さないよう PRIVATE に足した。機会は BTC が 約 53% 下がった日だけで、見込みは低い |
| fb_liq_aave3_ink | 載っている | 15:45 の別の回が先に載せ、Ink に共有の契約 0x9009cbd02d11437dc0c61e2bf905859781f2d981 が置かれた。こちらの読みでも問題なし。勝率は未測定で、割れてから 約 1 秒で取られ始める市場 |
| fb_keeper_musd_mezo | まだ | 契約は問題なし。Mezo の BTC の数え方が決まっておらず、ガス代の残高も無いので送れない。提案を書いた |
| fb_redeem_musd_mezo | まだ | 契約は問題なし。この先に取れるのは合計で最大 約 30 ドル |
| fb_keeper_lusd_eth | まだ | 契約は問題なし。ETH が 34% 下がるまで機会が無く、採算を出せない |

ほかの未審査は、契約も unit.py も前と同じなので、前の理由のまま飛ばした。

## Midnight（12-26 00:00）の直前の変更を読んだ
14:58〜15:25 に稼ぎ手が fb_liq_midnight_base の unit.py を変えた。差分を全部読み、テスト 98 件を動かして成功。
- 予備の借り手を最大 20 人足す変更は、契約の動きと合う：もう取られた人は飛ばし、借りた額を使い切った後の人は何もしない。
- 契約と minProfit の決め方は変わっていない（審査の版のまま）。
- 見張りの間を 0.25 秒にした効果は、本物の中継では未測定。

fb_liq_midnight_eth・fb_liq_midnight_bid_eth の差分も全部読んだ。変更は予備の借り手（最大 8 人）だけで、minProfit の決め方は同じ。

## 前の回に載せた 6 単位の状態
gnosis は共有の契約 0xff3739799a0f385b6a7297307883eaaa3aecc1e7 につながった（成績表の executor）。sonic は入金待ち。silo2_arb・venus_eth・revert_eth・fluid_eth は status/ai_live.json に止まった理由が出ていない。共有の契約は Arbitrum（0x237dc55f…）にも Ethereum（0x58fe1efb…）にも置かれているので、つながった見込み（4 単位そのものの記録では未確認）。

## エラーが多いもの（この 1 時間、半分以上）
どれも中継の混雑か、提供元が古いログを持たないこと。単位の誤りではないので止めない。
- 中継の時間切れ・空き無し：fb_liq_venus_arb（36 / 35 回）、fb_morpho_hold_arb（32 / 35）、fb_keeper_ripcord（55 / 43）、fb_liq_aave2_eth（24 / 43）、fb_liq_aave3_main_eth（25 / 38）、fb_liq_aave3_spark_eth（27 / 38）、fb_liq_comp2_main_eth（18 / 29）、fb_liq_morpho_eth（38 / 35）。
- 古いログが無い：fb_liq_aave3_monad（50 / 50）。
- 前の回は Arbitrum が中心だったが、今回は Ethereum の単位が 5 つ入った。
- cx_base_eurc_pool_liquidators（3 / 5）は中身が出ていない。回数が少ないので次の回に見る。

## wait（待っている出来事）
12-26 00:00：Midnight。12-28 09:00：fb_keeper_curve_fees_eth。12-28 の未明：fb_liq_impermax_base。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-02〜03：fb_liq_hypurrfi_hyperevm（4,172 ドル、健全度 1.00045）。2027-01-14：fb_keeper_cooler_eth。2027-02-24 04:10：fb_redeem_reth_eth。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと（5 だけ新しい）
1. **12-26 00:00 まで**：送る番地の Ethereum に 約 0.01 ETH を足すか（Midnight）。
2. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
3. Katana のお金の数え方：notes/proposals/2026-12-25-katana-cash.md
4. rETH の窓に時刻を合わせて送るか（2027-02-17 まで）：notes/proposals/2026-12-25-reth-window-timed.md
5. Mezo を送る係に足し、ガス代の BTC を入れるか（1 回きり 約 192 ドル）：notes/proposals/2026-12-25-mezo-cash.md

## 次の回の最初に見るもの
1. Midnight の結果（受領書と race_cum）。
2. fb_liq_impermax_base の時刻合わせの送信（live/early.py、15:50 に main へ。12-25 15:09 のオーナー許可と記録されている）が、12-28 の未明に動くか。この回では中身を読んでいない。
3. Ethereum の paper の列の混雑が続くか。
4. 1A に一番近い候補は fb_liq_impermax_base（足りないのは速さ）のまま。

## テスト
Linux が要る 3 ファイルを除く 417 ファイルを 12 組に分けて並列に回した：5,564 件が成功、飛ばした 2、失敗 0。
