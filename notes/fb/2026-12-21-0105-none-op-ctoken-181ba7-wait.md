# 作れるもの無し（2026-12-21 01:05 JST、builder-pc）

- 仮説：台帳 status/event_ledger.json（wiki 00:30 JST 版、top 600 行）で 7 日 2 件以上・番地 8 桁が notes/bots/live/requests に出ない清算の源のうち、資金のあるチェーン（limits.yaml にある）のものに、まだ写していない相手がいる。
- 測定（サーバーが中継で読んだ値。自分では RPC を呼んでいない）：
  - 該当は Beefy の harvest 多数（keeper_paper_beefy・notes/2026-12-14-0215-beefy-check.md で「呼んだ人の取り分 約 0.01%・赤字」と結論済み）と、清算の源 3 つだけ：
    Optimism の Compound v2 型 **0x181ba797**（7 日 4 件、ts 1797272464〜1797396538、送り主 sampled 0）、Base の Fraxlend 型 0x0fafbc73（2 件が 60 秒以内＝1 回の掃除。同じ型の 0xcd055f88 は Peapods の端数で「まねない」）、HyperEVM の Euler 0x94f5c76a（7 日 2 件。fb_liq_euler_hyperevm_f9bb が清算の起きた vault を自分で足す作り）。
  - u_earner_follow（210 ノート）の上位・markets.md（00:45 版・58 行）は 00:55 の回と同じで、資金のあるチェーンの行は全部に単位・本番・結論がある。
  - fb_ の成績（runner_ds.scoreboard）：プラスは fb_morpho_hold_arb 6.52・fb_morpho_hold_base 3.88・fb_liq_moonwell_split_base 0.017・fb_liq_moonwell_base 0.047 ドルだけ。ほかの型は増やさない。
- 依頼した：**fb-20261221-0105-op-ctoken-181ba7-liqs**（0x181ba797 の comptroller・symbol・underlying・getCash・totalBorrows と、OP ブロック 160,836,700〜160,899,000 の LiquidateBorrow。ブロックは Bedrock の 2 秒で換算＝依頼 fb-20261221-0005 の答えのブロック 160,954,459・ts 1797507695 と一致する式）。**未確認（答え待ち）**。
- 次の回：答えで comptroller が Moonwell（0xca889f40）なら fb_liq_moonwell_op が持っている。別の市場で清算者の受領書がガス後プラスなら、fb_liq_moonwell_op を写して fb_liq_comp2_op_181b を作る。端数・1 回の掃除なら作らない。
- 結論：この回の単位 0（取れなかった記録）。前の値＝fb_ の単位 42、後の値＝42。
