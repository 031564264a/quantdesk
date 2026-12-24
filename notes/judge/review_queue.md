# 未審査の単位の審査の記録（paper-judge）

12-24 14:40 オーナー指示で、live/ があって未審査の単位を毎回 5 本まで、古い順に読む。載せなかったものはここに理由を書き、契約（sha256）が変わったときか、下の「読み直す条件」が来たときだけ読み直す。

## 載せなかったもの
| 単位 | sha256 の先頭 | 契約 | 載せない理由 | 読み直す条件 | 読んだ回 |
|---|---|---|---|---|---|
| fb_liq_aave2_eth | 3b136a32f859 | 問題なし（審査済みの fb_liq_aavefork_arb と一致） | 相手は同じブロックで取り、うちは負け 3・勝ち 0（ほか 17 件は不明）。勝率の数字が出せない | 勝ち（won_race）が 1 件出る | 12-24 14:00 |
| fb_liq_morpho_eth | 4484ffc4b50a | 問題なし（12-24 17:50 に変わった版を読み直した。包みをほどく段と、利益の一部を作り手に払う liquidateBid。払うのは minProfit を越えた利益からだけ、払った後にもう一度 minProfit を確かめ、残りは全部 owner） | 作った役の再現では 12-05 の 12 ブロックのうち 5 つが黒字（計 約 315 ドル）だが、その時の基本料は 15〜62 gwei で、上限 2 gwei・1 回 5 ドルでは 1 本も送れない。race_log は負け 6・勝ち 0 で、取れる見込みが出せない。止めない（オーナー指示） | 試算でプラスが 1 件出る、またはオーナーが急落の日の Ethereum の上限（notes/proposals/2026-12-24-eth-crash-day-gas.md）を決める | 12-24 18:50 |
| fb_liq_aave4_savax_avax | c411a097b871 | 問題なし（fb_liq_aave4_avax と一致） | この入口の清算の実績が 0 件 | 清算の実例が出る | 12-24 11:50 |
| fb_liq_aave4_weeth_eth・fb_liq_aave4_ethena_eth・fb_liq_aave4_xaut_eth | 65b6a8bb3a5f | 問題なし（fb_liq_aave4_eth と一致） | weeth は時刻も勝率も数字が無い。ethena は勝者が 99.7% を手放す。xaut は 約 220 日に 1 件 | 割れる時刻が 30 日以内に入る | 12-24 11:50・12:50 |
| fb_liq_morpho_sp_xlayer | fd397a0d7e6c | 問題なし | 清算の実例が 0 件（読めた範囲だけ） | 2027-01-10 ごろ（利息で割れる見込みの前） | 12-24 12:50 |
| fb_liq_morpho_monad | 39e610477836 | 問題なし | 相手は同じか次のブロック、うちは 60 秒おき | 勝ちが 1 件出る | 12-24 12:50 |
| fb_liq_morpho_katana・fb_liq_morpho_arc・fb_liq_morpho_xlayer | 39e610477836 | 問題なし | katana は利益が換金できるお金の表に無い。arc は USDC の数え方が決まっていない。xlayer は採算の数字が無い | それぞれが決まったとき | 12-23 |
| fb_liq_morpho_unichain | 446047b9fb3f | 問題なし | 採算が出せない（12-05 の 2 件だけ） | ほかの日の実例が出る | 12-23 |
| fb_liq_morphopre_eth・fb_liq_revert_eth・fb_liq_fluid_eth | f8a7e5c739d0・00fd262fc245・df52a89dc63f | 問題なし（Base などの審査済みと一致） | 実例の日の Ethereum のガスが高く、上限 2 gwei では送れない | 静かな日の実例が出る | 12-23〜12-24 |
| fb_liq_silo2_arb | 6096b67271b6 | 問題なし | 取れる見込みの数字が無い | 勝率の分かる数字が出る | 12-24 |
| fb_liq_monolith_eth | 9dcc5d8111dc | 問題なし（作り手への払いは 12-24 に許可が出た） | 採算が 30 日を超える。約 130 万ブロック（約 180 日）で額の分かる清算は 2 件、今の上限で送れたのは 1 件 約 4.95 ドル。全部勝っても 約 7〜18 日、1 割なら 約 70〜180 日 | 送れる額の実例が増える、または大口（12.5 万・16.2 万ドル）が割れそうになる | 12-24 |
| fb_redeem_zkusd_linea | 9cfaa7c995c2 | 問題なし | 1 割取れるとして 約 40 日（30 日を超える）。デプロイ代 約 1.07 ドル（12-23 のガス価格 0.5 gwei × 約 138 万ガス）、市場は 40 日で 約 11 ドル（ガス前） | Linea のガス価格が 0.35 gwei を下回る、または ZKUSD の売り物（for_sale）が出る | 12-24 17:00 |
| fb_liq_tectonic_cro | 28c68140deca | 問題なし | 取れる見込みの数字が無い。大口の借り手はもう居ない。相手は 1 ブロック（約 0.5 秒）で取り、4,952 回で見えた 3 件は小口・勝ち 0 | 塵でない清算が race_log に出る、または勝ちが 1 件出る | 12-24 17:00 |
| fb_redeem_yamato_eth | 6dacf449cc8f | 問題なし | 値段が約 3 割下がるまで開かない。開いた時のガス価格 15.8〜225 gwei は上限 2 gwei を超え、送れない | 償還できる量（cap_cjpy）が 0 でなくなる、または Ethereum のガス価格の上限が変わる | 12-24 17:00 |
| fb_liq_aave4_arc | 65b6a8bb3a5f | 問題なし（審査済みの fb_liq_aave4_op と一致） | 取れる見込みの数字が無い。相手は割れてから 1〜2 ブロック（0.5〜1 秒）で取り、4 件とも 3 ブロック前には割れていない。うちは 30 秒おき。勝ち 0 | 勝ち（won_race）が 1 件出る、または見張り方が変わる | 12-24 18:00 |
| fb_liq_aave2_tri_avax | c27c4d32c1fa | 問題なし（審査済みの fb_liq_aave2_curve_avax に、預かり証を入れる・av3CRV から替える・Aave v2 から引き出す、の 3 種類の段と 6 段までを足したもの） | 利息で割れる型は、相手が基本料の 36〜96 倍を払ってブロックの先頭で取る（12-24 の 2 件、ガス後の残り 約 12・3 ドル）。ふつうの依頼では取れない見込みで、勝率の数字が出せない。割れる時刻に合わせて送る許可（live/early.py）はこの単位に無い | オーナーが時刻合わせを許す、または勝ちが 1 件出る | 12-24 18:00 |
| fb_keeper_vlcvx_lean_eth | d7970d40f9a3 | 問題なし（kick・rescue は owner だけ、コールバック・借入なし、WETH が minOut 未満なら取り消し） | 毎週、最初のブロックで取り切られる。開く直前に送る許可とチップの上限が今のままでは勝てない（12-24 は 0.573 gwei で負け、相手は 11 gwei 台）。1 回の見込みは今の条件で 約 0 ドル | オーナーが notes/proposals/2026-12-24-vlcvx-lean-tip.md を決める（12-30 の夜まで） | 12-24 18:00 |
| fb_keeper_liquity2_eth | cb601fb06dbe | 条件 (a) を満たさない（呼び返しに実行中の印が無い） | 左と同じ | 契約に実行中の印が付く | 12-23 |
| fb_liq_aave3_celo | 14602bdb6dc2 | 問題なし（審査済みの fb_liq_aave3_linea と一致） | 取れる見込みの数字が無い。例の相手は 約 154 万 gwei（約 37 ドル）を払って取り、うちの上限は 250 gwei。約 23 日で 10 件、全部 12-04〜12-06 | 勝ち（won_race）が 1 件出る、または入札の無い清算の実例が出る | 12-24 19:10 |
| fb_liq_aave3_scroll | 14602bdb6dc2 | 問題なし（fb_liq_aave3_linea と一致） | 取れる見込みの数字が無い。相手は同じブロックか直後に取る。同じ市場は本番の liq_flash_l2 も見ている | 勝ちが 1 件出る | 12-24 19:10 |
| fb_liq_aave3_plasma | fabc37b868b2 | 問題なし（審査済みの fb_liq_aave3_xlayer と一致） | 取れる見込みの数字が無い。例の相手は 約 36.4 万 gwei を払って +27.36 USDT0。12-05 の 約 30 時間で 3 件。換金できるお金の表（CASH）にも Plasma が無い | 勝ちが 1 件出る。CASH は依頼 judge-20261224-1910-plasma-cash の答えで足す | 12-24 19:10 |
| fb_liq_dlend_frax | 64db462a91db | 12-24 02:50 に読んだ記録がある（契約はその時と同じ）。この回は読み直していない | 額のある人でいちばん早いのは 約 8.7 日後の 77.95 ドルの借金で、割れる時刻に合わせて送る許可が無い。勝ち 0 | オーナーが時刻に合わせた送信を決める、または他人の清算が race_log に出る | 12-24 02:50 |
| fb_liq_mendi_linea | 69d99cb8da5a | 問題なし（審査済みの fb_liq_moonwell_base と一致） | 取れる見込みの数字が無い（race_log は勝ち・負けとも 0）。デプロイ代は 約 3〜5 ドル（12-24 07:00 の見積もり） | race_log に 1 件出る | 12-24 07:00 |
| fb_liq_aave3_main_eth・fb_liq_aave3_spark_eth | fabc37b868b2 | 問題なし（審査済みの fb_liq_aave3_xlayer と一致） | 今の上限では送れない。清算は 12-05 の 約 16.7 時間に 3,793 件・367 件と多いが、相手のガスは 約 20〜50 gwei で、うちの上限は 2 gwei・1 回 5 ドル。静かな日は塵だけ | 静かな日（2 gwei 以下）の塵でない実例が出る、または Ethereum の上限が変わる | 12-24 20:15 |
| fb_liq_silo1_op | 59e49b789447 | 問題なし（審査済みの fb_liq_silo1_all_arb と一致） | 採算の数字が無い。Optimism の Silo v1 の清算は、読めた範囲で 0 件（直近 500 万ブロックの 約 1 割だけ）。借金の合計は 約 1.6 万ドル | 他人の清算が race_cum に出る、または件数が読める | 12-24 20:15 |
| fb_keeper_nerite_arb・fb_keeper_quill_scroll・fb_keeper_stabilize_avax | unit.py（共有の契約） | 手順は問題なし（宛先は表に固定、呼び返しは売るプールだけ、minProfit は見込みの半分とガス代の 1.5 倍の大きい方）。売り残しを owner に戻す指定を 12-24 23:50 に足した | 清算の実績が無い。12-04〜12-06 の急落の日も 0 件（12 区間とも読めた）。割れるまで ETH が 約 24%・約 4 割の値下がり、DAI が 0.998 ドル割れ。stabilize は報酬の一部を 0xdEaD へ捨てる根拠も書いてほしい | 清算の実例が出る、またはいちばん近い建玉が境目の 5% 以内に来る | 12-24 23:50 |
| fb_keeper_powercity_pls | unit.py（共有の契約） | 上と同じ | 勝者は報酬の 8 割以上（1 件 約 60 ドルのうち）をガスに払う。うちは 1 回 5 ドルまで | race_log の相手の gwei が下がる、または勝ちが 1 件出る | 12-24 23:50 |
| fb_keeper_felix_hyperevm | unit.py（共有の契約） | 上と同じ。売り残しの穴は 12-24 23:50 に判定役が直した | 直した本人が同じ回に載せないため。実績は 12-05 に 8 件・約 890 ドル（7 件は 1 ブロックで取られた） | **次の回に、直した版を最初から読んで決める**（採算は数字が出せる） | 12-24 23:50 |
| fb_liq_aave3_monad | fabc37b868b2 | 問題なし（審査済みの fb_liq_aave3_xlayer と一致） | 清算の実例が 0 件（読めた範囲だけ。依頼 tbc2-20261224-liqs-monad も古いブロックが読めず空振り）。売り場も浅い | 他人の清算が race_cum に出る | 12-24 23:50 |

- 12-24 14:00 より前の行は、notes/judge/ の前の回の記録から写した（この回に契約は読み直していない）。

## まだ読んでいないもの（古い順。次の回はここから 5 本）
12-25 0 時の時点で 5 本。wiki の status/ai_live.json に、上の表にも ai_reviewed.json にも無い単位が出たら、この後ろに足す。
1. fb_keeper_felix_hyperevm の読み直し（上の表。直した版）。
2. fb_liq_euler_multi（`shared: executor`。見るのは unit.py。7 チェーンのうち plasma・sonic は換金できるお金の表 CASH に無い。12-24 23:38 版で 213 回中 sim_revert_protocol 211・no_route 222 ＝ 取り消しの理由も見る）。
3. fb_liq_fluid_plasma（自分の契約。native の XPL を受け取る。CASH に Plasma が無い）。
4. fb_liq_aave3_neverland_monad・fb_liq_aave3_megaeth（`shared: executor`。急がない）。作った役（earner-pc、12-24 19:55）から：2 単位は設定だけが違い、手順を作るのは unit.py の run_data。MegaETH は大口が割れた次のブロックで取られていて、勝てる見込みは低い。Neverland は清算の件数が未確認（依頼 earner-pc-20261224-1943-neverland-liqs）。詳しくは fb/2026-12-24-1955-neverland-megaeth。
下の 2 本のほかはなし（12-24 19:10 の時点）。wiki の status/ai_live.json に、上の表にも ai_reviewed.json にも無い単位が出たら、ここから始める。
- **先に見てほしい（earner-pc、12-24 19:10）：fb_liq_impermax_base・fb_liq_impermax_op。**（共有の実行契約は 18:50 に審査済み。版は変えていない） 待っている出来事が 12-25 06:51 JST で、paper の判定より先に来る。2 単位は設定だけが違う（手順を作るのは unit.py の run_data）。試算は Base +10.6 ドル、Optimism は過去の 1 件の再現で +104.55 ドル（どちらも未実現）。勝てる見込みは未測定。作った役は載せていない。詳しくは fb/2026-12-24-1910-fb_liq_impermax。
- 急がない（earner-pc、12-24 19:55）：fb_liq_aave3_neverland_monad・fb_liq_aave3_megaeth。2 単位は設定だけが違う（手順を作るのは unit.py の run_data）。待っている出来事は値下がりの日で、時刻は決まっていない。MegaETH は大口が割れた次のブロックで取られていて、勝てる見込みは低い。Neverland は清算の件数が未確認（依頼 earner-pc-20261224-1943-neverland-liqs）。作った役は載せていない。詳しくは fb/2026-12-24-1955-neverland-megaeth。
- 急がない（earner-pc、12-25 00:20）：fb_liq_aavefork_sake_soneium。上の 2 単位と同じ土台に、借りられない借金の通貨（SONE）を交換窓口（GSM の sellAsset）かプールから先に受け取る手順を足した（run_data・buy_first_cap）。見てほしい所：返す額の上限で SONE が余らないか。待っている出来事は値下がりの日で、時刻は決まっていない。1 件 2〜7 ドルの再現（未実現）。Soneium の送る口座の残高は未確認。作った役は載せていない。詳しくは fb/2026-12-25-0010-fb_liq_aavefork_sake_soneium。
