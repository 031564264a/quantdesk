# 未審査の単位の審査の記録（paper-judge）

12-24 14:40 オーナー指示で、live/ があって未審査の単位を毎回 5 本まで、古い順に読む。載せなかったものはここに理由を書き、契約（sha256）が変わったときか、下の「読み直す条件」が来たときだけ読み直す。

## 載せなかったもの
| 単位 | sha256 の先頭 | 契約 | 載せない理由 | 読み直す条件 | 読んだ回 |
|---|---|---|---|---|---|
| fb_liq_aave2_eth | 3b136a32f859 | 問題なし（審査済みの fb_liq_aavefork_arb と一致） | 相手は同じブロックで取り、うちは負け 3・勝ち 0（ほか 17 件は不明）。勝率の数字が出せない | 勝ち（won_race）が 1 件出る | 12-24 14:00 |
| fb_liq_morpho_eth | 39e610477836 | 問題なし（Base の本番 liq_morpho_base の写し） | 取られた清算の再現 6 件でプラス 0、負け 6・勝ち 0。取れる見込みが出せない。止めない（オーナー指示） | 再現（replay_cum）か試算でプラスが 1 件出る | 12-24 14:00 |
| fb_liq_aave4_savax_avax | c411a097b871 | 問題なし（fb_liq_aave4_avax と一致） | この入口の清算の実績が 0 件 | 清算の実例が出る | 12-24 11:50 |
| fb_liq_aave4_weeth_eth・fb_liq_aave4_ethena_eth・fb_liq_aave4_xaut_eth | 65b6a8bb3a5f | 問題なし（fb_liq_aave4_eth と一致） | weeth は時刻も勝率も数字が無い。ethena は勝者が 99.7% を手放す。xaut は 約 220 日に 1 件 | 割れる時刻が 30 日以内に入る | 12-24 11:50・12:50 |
| fb_liq_morpho_sp_xlayer | fd397a0d7e6c | 問題なし | 清算の実例が 0 件（読めた範囲だけ） | 2027-01-10 ごろ（利息で割れる見込みの前） | 12-24 12:50 |
| fb_liq_morpho_monad | 39e610477836 | 問題なし | 相手は同じか次のブロック、うちは 60 秒おき | 勝ちが 1 件出る | 12-24 12:50 |
| fb_liq_morpho_katana・fb_liq_morpho_arc・fb_liq_morpho_xlayer | 39e610477836 | 問題なし | katana は利益が換金できるお金の表に無い。arc は USDC の数え方が決まっていない。xlayer は採算の数字が無い | それぞれが決まったとき | 12-23 |
| fb_liq_morpho_unichain | 446047b9fb3f | 問題なし | 採算が出せない（12-05 の 2 件だけ） | ほかの日の実例が出る | 12-23 |
| fb_liq_morphopre_eth・fb_liq_revert_eth・fb_liq_fluid_eth | f8a7e5c739d0・00fd262fc245・df52a89dc63f | 問題なし（Base などの審査済みと一致） | 実例の日の Ethereum のガスが高く、上限 2 gwei では送れない | 静かな日の実例が出る | 12-23〜12-24 |
| fb_liq_silo2_arb | 6096b67271b6 | 問題なし | 取れる見込みの数字が無い | 勝率の分かる数字が出る | 12-24 |
| fb_liq_monolith_eth | 9dcc5d8111dc | 問題なし（作り手への払いは 12-24 に許可が出た） | 採算が 30 日を超える。約 130 万ブロック（約 180 日）で額の分かる清算は 2 件、今の上限で送れたのは 1 件 約 4.95 ドル。全部勝っても 約 7〜18 日、1 割なら 約 70〜180 日 | 送れる額の実例が増える、または大口（12.5 万・16.2 万ドル）が割れそうになる | 12-24 |
| fb_keeper_liquity2_eth | cb601fb06dbe | 条件 (a) を満たさない（呼び返しに実行中の印が無い） | 左と同じ | 契約に実行中の印が付く | 12-23 |

- 12-24 14:00 より前の行は、notes/judge/ の前の回の記録から写した（この回に契約は読み直していない）。
- fb_liq_dlend_frax・fb_liq_mendi_linea は、前の回に契約を読んだ記録がある（12-24）。載せない理由はその回の記録を見て、次の回にここへ書く。

## まだ読んでいないもの（古い順。次の回はここから 5 本）
fb_liq_tectonic_cro・fb_keeper_curve_fees_eth（12-28 09:00 の回収の前に）・fb_redeem_zkusd_linea・fb_keeper_cooler_eth・fb_redeem_yamato_eth・fb_liq_fluid_poly・fb_liq_aave4_arc
