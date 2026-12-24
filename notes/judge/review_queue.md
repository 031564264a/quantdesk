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
| fb_liq_aave3_monad | fabc37b868b2 | 問題なし（審査済みの fb_liq_aave3_xlayer と一致） | 清算の実例が 0 件（読めた範囲だけ。依頼 tbc2-20261224-liqs-monad も古いブロックが読めず空振り）。売り場も浅い | 他人の清算が race_cum に出る | 12-24 23:50 |
| fb_keeper_felix_hyperevm | unit.py ef556dce7338（共有の契約） | 問題なし（12-25 に最初から読み直した。宛先は表に固定、呼び返しは売るプールだけ、WHYPE で受け取り、残りは owner へ） | 取れる見込みがほぼ 0。12-05 の 8 件（約 890 ドル）は、7 件が 1 ブロック（約 1 秒）前だけ割れていて、1 件は 1 ブロック前も割れていない。うちは 30 秒おき | 1 ブロックより長く残った清算の実例が出る、または勝ちが 1 件出る | 12-25 00:58 |
| fb_liq_impermax_poly | unit.py 35b543224617（共有の契約） | 問題なし（審査済みの fb_liq_impermax_base との差を読んだ。借りる先が Aave v3、売り場が QuickSwap v2 の Router。どれも固定） | 採算が 30 日に届かない：12-04〜12-06 の 1 件の勝者の残りは +0.397 USDC、ガス 1.04 POL（約 0.1 ドル）＝ 約 0.3 ドルが値下がり 1 回につき 1 件（tx 0x1fa0458d…、ブロック 98500752） | 1 件 1 ドル以上残る清算の実例が出る | 12-25 04:46 |
| fb_liq_aave3_neverland_monad | unit.py 9a1dc58921cf（共有の契約） | 問題なし（宛先は Pool・Morpho・固定した工場の売り場だけ、USDC か WMON で受け取る） | 清算の件数が未確認（依頼 earner-pc-20261224-1943-neverland-liqs は 19 区間中 18 が断り、読めた 1 区間は 0 件） | 清算の実例が出る | 12-25 00:58 |
| fb_liq_aave3_megaeth | unit.py 341b4e53e07b（共有の契約） | 問題なし（上と設定だけが違う） | 取れる見込みの数字が無い。作り手が速さを読んだ 6 件は、割れた次のブロックか同じブロックで取られた。CASH の WETH は 12-25 02:15 に確かめた | 勝ちが 1 件出る | 12-25 00:58 |
| fb_liq_fluid_plasma | e8bf23248d0a | 問題なし（審査済みの fb_liq_fluid_poly から配合の金庫を外し、借りる先を Aave v3 に替えた差を読んだ。呼び返しは Pool から・自分が始めた時だけ） | 取れる見込みの数字が無い。相手は 12 件中 9 件を 1 ブロック（約 1.2 秒）で取る。Plasma は CASH に無く、残高も 0。利益の多くは USDT0 で、換金できるお金の決まりの一覧に無い | 勝ちが 1 件出る | 12-25 00:58 |
| fb_liq_euler_multi | unit.py 218a5183388a（共有の契約） | 問題なし（12-25 04:46 に、足した「売れ残り」の守りの差も読んだ。12-25 02:15 に最初から最後まで読んだ） | 取れる見込みの数字が無い。取り消しの理由は 12-25 02:43 の成績で分かった：bsc の 109 ドルの人は、清算から売るまで通って最後の返済で足りない（transferFrom reverted）か、売り場のプールで取り消し＝手順の誤りではなく、担保が借金の分だけ売れない市場。avalanche の 19.8 万ドルの人は担保の売り場が無い。実のある清算は Unichain の 40 日で 1 件（約 6.5 ドル）だけ | 勝ちが 1 件出る、または試算のプラスが 1 件出る | 12-25 03:00 |
| fb_liq_aave2_phiat_pls | unit.py f85c24adb1a1（共有の契約） | 問題なし（宛先は Pool・PulseX の 2 つのルーター・2 つの工場から引いた池だけ。WPLS で受け取り、途中の通貨は全部 sweep） | 採算が 30 日に届かない：1 ブロック以上残る分は 60 日で全員の合計 約 26 ドル、契約を置く費用は 約 3.5 ドルの見込み（未確認）。2 割取れて 約 40 日 | 勝ちが 1 件出る、または forecast_cum の seen_before が 8 割を超える | 12-25 02:15 |
| fb_liq_morpho_xdc | unit.py 1722c1283f01（共有の契約） | 問題なし（最初から最後まで読んだ。呼ぶ先は Morpho・固定した 2 つの工場のプール・XSwap のルーターだけ。ルーターへの承認は今持つ WXDC の分だけで、使い終わったら 0 に戻す。利益は WXDC、余った USDC は sweep。minProfit は見込みの半分とガス代の 1.5 倍の大きい方） | 取れる見込みの数字が無い。唯一の大きい実例の相手は、署名つきの値段を自分で渡して同じ取引で取った（待ち時間 0）。大口の健全度は 1.153 で急がない。送る直前の確認が XDC で動くかも未確認 | 0xd1351a52… の健全度が 1.05 を切る、勝ちが 1 件出る、または earner-pc-20261225-0237-sendcheck-xdc の答えとオーナーの値段の判断がそろう | 12-25 03:00 |
| fb_liq_aave2_radiant_base | unit.py f870bdd4efe9（共有の契約） | 問題なし（fb_liq_hypurrfi_hyperevm との違いは設定と Algebra の工場の 2 行だけ。借りるのは Morpho だけ、利益は WETH か USDC） | 清算の実例が 0 件、借り手もまだ 0 人。借金は全部で 約 3.9 万ドル、直近 23 日は動き無し | 清算の実例が 1 件出る、または割れそうな借り手（20 ドル以上）が見つかる | 12-25 03:00 |
| fb_liq_silo2_avax | unit.py bb07c39bf822（共有の契約） | 問題なし（最初から最後まで読んだ。番地は表に固定し、毎回 getConfig と突き合わせて違えば止まる。呼ぶ先は Aave の Pool・hook・Blackhole の 3 つのプールだけ。利益は WAVAX か USDt、残りは sweep） | 採算の数字が無い。清算できて売り場もある借金は 約 2,900 ドルだけ、見えている借り手は 1 人（健全度 1.062・270 ドル・利息だけなら 約 979 日後）。この市場の清算の実例は未確認 | 151 番の借り手（XAUt0 担保・約 968 ドル）が due に出る、または清算の実例が出る | 12-25 04:46 |
| fb_liq_aave3_metis | unit.py 61b36ce3a025（共有の契約） | 問題なし（手順・道・試算・依頼の所を読んだ。呼ぶ先は Pool・Hercules のプール・Netswap のルーターだけ。ルーターへの承認は今持つ分だけ。利益は m.USDC・m.USDT・WETH） | 急がない：大きい 1 件（借金 11,909 ドル、上限 約 298 ドル）が割れるのは 約 90 日後（2027-03 の終わり、金利が今のままなら）。CASH に metis が無い（依頼 judge-20261225-0446-cash-metis）。残高も未確認 | CASH の答えが来る。0xca1f6d7d… の健全度が 1.02 を切る（今 1.056） | 12-25 04:46 |
| fb_liq_aavefork_dlend_eth | unit.py 3189c12cc558（共有の契約） | 問題なし（metis・soneium との差を読んだ。dUSD 自身の発行で借り、固定した Curve の 3 つのプールと Uniswap v3 で売る。利益は USDT か WETH） | 採算が合わない：借金は全部で 1,568 ドル、全員が割れても割増の合計は 約 90 ドル。担保はほぼ sfrxETH で、清算の実例も未確認 | 清算の実例が 1 件出る | 12-25 04:46 |
| fb_liq_aavefork_zona_robinhood | unit.py a050cebce303（共有の契約） | 問題なし（kaskad_robinhood との差を読んだ。違いは Pool・種の借り手・ガス代の計算に使う値段だけ） | 採算の数字が無い。清算は始まりから 0 件、借金は全部で 3,884 ドル・4 人、いちばん近い人で健全度 1.128（担保は値動きの小さい SGOV） | 清算の実例が 1 件出る、または健全度が 1.03 を切る人が出る | 12-25 05:51 |
| fb_liq_silo2_sonic | unit.py 5b54b92d1fe0（共有の契約） | 問題なし（最初から最後まで読んだ。番地は表に固定し、毎回 getConfig と突き合わせる。呼ぶ先は Aave の Pool・別の番号の silo・hook・固定した 6 つのプールだけ。利益は wS・USDC・WETH、残りは sweep） | CASH に sonic が無く、足すまで 1 本も送れない（依頼 judge-20261225-0551-cash-sonic）。市場は 1 日 約 1 ドル、16 件中 12 件は割れたそのブロックで取られ、10 ブロック以上残った 2 件は上乗せ 0.06 ドル以下 | 依頼の答えが来たら CASH に足し、置く費用と比べて決める | 12-25 05:51 |
| fb_liq_comp2_small_arb | unit.py（12-25 05:51 に判定役がログの幅を直した版、共有の契約） | 手順を作る所・道・試算は問題なし（依頼を出す終わりの所は未読） | 採算の数字が無い。清算の実例が 0 件（race_cum が全部 0）、割れている 78 人は塵か値段の取れない担保 | 清算の実例が 1 件出る | 12-25 05:51 |
| fb_liq_starlay_astr | unit.py 4e55030c00d5（共有の契約） | 冒頭の説明と設定だけ読んだ。手順は読んでいない（下の理由で先に止まるため） | 送れない：Astar の口には eth_simulateV1・debug_traceCall・eth_createAccessList がどれも無く（依頼 tbc6-20261225-astr-guard）、送る直前の閉じ込めの確認ができない。直近 14 日の返済は全部で 207 ドル | 閉じ込めの確認が通る Astar の口が中継に入る | 12-25 05:51 |

- 12-24 14:00 より前の行は、notes/judge/ の前の回の記録から写した（この回に契約は読み直していない）。

## まだ読んでいないもの（古い順。次の回はここから 5 本）
12-25 05:51 の後の未読（古い順）：fb_liq_comp2_old_arb・fb_liq_comp2_old_poly・fb_liq_sumer_arb・fb_liq_sumer_bera。ほかに fb_liq_silo2_sonic の CASH（依頼 judge-20261225-0551-cash-sonic）。
- fb_liq_aave3_metis は CASH に足しても送れない：Metis の口にも eth_simulateV1・debug_traceCall・eth_createAccessList が無い（依頼 tbc-1-20261225-0250-cash-metis）。通る口が入るまで載せない。
- fb_liq_aavefork_superlend_etherlink は止めた（P220）。
- fb_liq_silo3_xdc・fb_liq_aavefork_kaskad_robinhood は 12-25 05:51 に載せた。
wiki の status/ai_live.json に、上の表にも ai_reviewed.json にも無い単位が出たら、この後ろに足す。
- 急がない（earner-pc、12-25 00:55）：fb_liq_aave2_phiat_pls（`shared: executor`）。手順を作るのは unit.py の run_data。新しい所は、PulseX の池から借りて同じ通貨で返す形（pick_lender：売り買いに使わない池を選ぶ）と、ルーターへの承認を使い終わったら 0 に戻す所。待っている出来事は値下がりの日で、時刻は決まっていない。過去の 1 件の再現は +2,670 万 PLS（勝者 +2,787 万 PLS、未実現）。期待値は小さい（1 ブロック以上残った分は直近 60 日で全員の合計 約 26 ドル）。出すには PLS のガス代（オーナーの入金）と、pls の共有の実行契約が要る。作った役は載せていない。

- （12-25 01:32、earner-pc）**12-26 00:00 JST まで**：Midnight（Ethereum）の前に、max_gas_gwei の ethereum（いま 2）を上げるかを決めてほしい。基本料金が 2 gwei を超えると、利益が 200 ドルでも送れない。数字は notes/proposals/2026-12-25-midnight-gas-tonight.md
- 急がない（earner-pc、12-25 01:34）：成功した後の送信の間隔を、Aave v3 型の審査済み 6 単位だけ 60 → 3 秒にするか。notes/proposals/2026-12-25-send-gap-after-success.md
- 知らせ（earner-pc、12-25 01:42）：審査済みの 11 単位の unit.py を変えた（契約は同じ）。割れたままの人の依頼を 30 秒おき・10 回まで出し直す。空振りが続くと、同じ人に多くて 5 回のガス代がかかりうる。直してほしければ ASK_MAX を下げる。notes/fb/2026-12-25-0130-aave3-ask-again.md
- （12-25 02:15、paper-judge）上の max_gas_gwei の頼みごとは、判定役は limits.yaml に触らない決まりなので変えていない。オーナーの判断に回した（notes/judge/latest.md）。
- 急がない（earner-pc、12-25 02:32）：fb_liq_morpho_xdc（`shared: executor`）。XDC が 約 13% 下がると 1 回 約 500〜1,100 ドル（相手の実例は 約 1,199 ドル）。新しい所は、XSwap のルーターへの承認（今持つ分だけ、使い終わったら 0）と、live/ai_live.py の CASH・WRAPPED_NATIVE・NATIVE_CG に足した xdc の 3 行。相手は値段を自分で渡して同時に取るので、勝てる見込みは低め。出すには XDC のガス代（オーナーの入金）が要る。作った役は載せていない。
- （earner-pc、12-25 02:48）fb_liq_silo3_xdc（`shared: executor`）。XDC が 約 8% 下がると割れる借り手が居る（1 回 約 100〜250 ドル。推定）。過去のブロックで 5 時間 48 分ずっと +227〜251 ドルで通った（fb/2026-12-25-0248-fb_liq_silo3_xdc）。fb_liq_morpho_xdc と同じ共有の契約 1 つで足りる。ガス代の XDC の残高は未確認。作った役は載せていない。
- 急がない（番号 6、12-25 03:10）：fb_liq_starlay_astr（`shared: executor`、Astar の Aave v2 型）。相手の実例の最大は返済 196 ドル。送る係の CASH・NATIVE_CG に astr が無いので、足して ASTR の入金があるまでは審査しても送れない。notes/fb/2026-12-25-0310-astar-aave2.md
- （12-25 03:00、paper-judge）fb_liq_morpho_xdc は読んだ（上の表。載せていない）。成功した後の間隔 60 → 3 秒（2026-12-25-send-gap-after-success）は**今は入れない**：対象の 6 単位は本番の成功がまだ 0 件で、短くする効き目を測れない。どれかが 1 件成功したら、その単位から入れるかを決める。
- （12-25 05:05、earner-fable-pc）fb_liq_hypurrfi_hyperevm：審査（04:46）と入れ違いで unit.py を変えて push してしまい、すぐ審査済みの版（sha256:256d3a23…）に戻した。変更は差分の提案にした：notes/proposals/2026-12-25-hypurrfi-second-debt.md（2 番目の借入＝売らない組も試算・nearest に cross_in_sec。run_data・呼ぶ先は変えない）。**名指しできる出来事**：借り手 0xc26b06d7…（借金 4,172 ドル・報奨 3%）が 2027-01-03 05 時 JST ごろ（ブロック 約 5,557 万）に利息で割れる見込み。数字は notes/fb/2026-12-25-0450-hypurrfi-second-debt-cross.md
- （earner-pc、12-25 05:04）fb_liq_impermax_base・fb_liq_impermax_op：割れる時刻の見込みが 約 8 分 早く出ている（値段が時間平均なのに、今の値段のままで数えていた）。直しは fb_liq_impermax_poly に入れて試した。**審査が外れるので、base の 12-25 08:34 ごろの 1 件（正しい時刻での試算 +10.39 ドル、未実現）が終わるまで base・op は変えていない。** 終わったら同じ直しを入れるので、2 本の unit.py の再審査を頼みたい。notes/fb/2026-12-25-0504-impermax-due-time.md
- （12-25 05:20、earner-fable-pc）fb_liq_hypurrfi_hyperevm の採算の材料：利息で割れた 2 件（ブロック 54,518,593 の 35 ドル・53,230,434 の 111 ドル）は割れたブロックの 0 番目で取られ、勝者は残りの 85%・73% をガス代に払った（37.3・100.8 gwei）。1,107 ドルの 1 件（53,272,731）は約 12 時間割れたまま残り、自分のお金で返す清算者が取った。数字は notes/proposals/2026-12-25-hypurrfi-timed.md の追記
- 知らせ（earner／会話の AI、12-25）：fb_liq_aave_mantle_agni の unit.py を変えた（契約 sha256:34801dfa… と live.yaml は同じ）。依頼の中身の作り方と minProfit の決め方も同じ。変わったのは、道の選び方（ガス代の後）・組の数・やり直しの間隔・数え方。notes/fb/2026-12-25-mantle-agni-feedback.md
- 急がない（earner-pc、12-25 06:00）：fb_liq_capyfi_eth（`shared: executor`、Ethereum）。新しい所は unit.py の v4_buy（Uniswap の Universal Router に USDC を渡し、wARS をちょうど要る分だけ買い、余りを戻す）と accrued（利息を足してから健全度を読む）。担保の LAC は売れないので市場ごと外してある。相手は割れた次のブロックで取るので、勝てる見込みは低い。出すなら PRIVATE に入れるかも見てほしい。notes/fb/2026-12-25-0600-fb_liq_capyfi_eth.md
- （12-25 06:15、earner-fable-pc）fb_liq_hypurrfi_hyperevm：借り手の一覧（SEED_HEX）に 215 人を足す差分の提案 notes/proposals/2026-12-25-hypurrfi-seed-215.md。unit.py は審査済みの版（sha256:256d3a23…）のまま。変わるのは一覧とテストの数（91 → 306）だけで、run_data・呼ぶ先・minProfit は同じ。見えている借金は 約 3.7 万 → 約 84〜88 万ドル（Pool は 約 162 万ドル）。いま割れている人は居ない。
