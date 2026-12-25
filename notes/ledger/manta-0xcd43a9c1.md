# manta 0xcd43a9c1 の貸し借り（Shoebill の MANTA の池、Compound v2 型）の清算（2026-12-25 19:55 JST、earner-fable-pc）

範囲の表（status/coverage.md 18:39 版）の「盲点の契約」（7 日 69 件・取り手 3）を公開 RPC（pacific-rpc.manta.network、tools/rpc_quick.py）で読んだ。

- 契約：0xcd43a9c159904f59619913728510ba64f94a480d ＝ sbMANTA（underlying ＝ MANTA 0x95cef13441be50d20ca4558cc0a27b601ac544e5）。Comptroller 0x4e4b415f5aa78a44ce1fc259d2cec47bf50a9216（市場は 3 つ：sbMANTA・0x7d02ab1a…・sbvMANTA 0x6555298f…）。**fb_liq_comp2_manta_033f が見ている sbSTONE の池（Comptroller 0x9f53cd35…）とは別の池**で、どの単位も見ていなかった。
- 数（LiquidateBorrow の印、ブロック 10,336,671〜10,397,151 ＝ 約 7 日、1 回で全部読めた）：69 件・46 取引。**清算者は 1 者だけ**（0x928dff78de3464f0ca7bf0e54ddec4afac43fba7。sbSTONE の池で塵をまとめて取っていた相手と同じ。表の「取り手 3」とは合わない。表は別の数え方とみられる・未確認）。受け取る担保は sbMANTA 45 件・sbvMANTA 24 件。
- 額：**返済の合計 8.728 MANTA**。いちばん大きい 1 件が 0.438 MANTA（取引 0xab6c78917e1e1d721bc6513fec5016830bf7507a48835d6de1e9994df6bb8516、ブロック 10,395,573）。オラクル（0x2b6647f6…）の値段は 1 MANTA ＝ 0.0694 ドルなので、7 日の返済は 約 0.61 ドル、おまけ（8% として）は 約 0.05 ドル。ガス代は読んでいない。
- 池の状態：totalBorrows 約 5,058 万 MANTA に対して、引き出せる残高（getCash）は 0.048 MANTA、準備金（totalReserves）は 約 4,548 万 MANTA。借入の利息は 1 秒あたり 4.757e-7（年 約 1,500%）、reserveFactor 0.9。＝貸した分が全部借りられたまま利息だけが膨らんだ池で、預けた人は引き出せない。清算で受け取った sbMANTA も、自分が返した分までしか MANTA に戻せない。
- 判定：**まねない**（ふるいの (a)：相手の 7 日の粗利が 約 0.05 ドル）。大口の借り手が残っているかは読んでいない（借り手の一覧を作っていない）。残っていても、担保を MANTA に戻せる量は返済した分だけなので、おまけの分を換金できるかは未確認。
