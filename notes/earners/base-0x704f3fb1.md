# 稼いでいる主体：Base 0x704f3fb19a6d5d33605f95a7e0ceb532af6048a0 ほか（Moonwell の小口清算）

出典：Dune 公開クエリ 8816397・8816439・8816471（2026-09-23 実行、読み取りのみ）。Moonwell（Compound v2 型）の LiquidateBorrow。
liquidator 列はイベントの liquidator（EOA か清算用コントラクトかは未確認）。

## 手口
- 関数：Moonwell の mToken `liquidateBorrow(borrower, repayAmount, mTokenCollateral)`。
- 2026 年 9 月の Base：213 回・清算者 41、1 位は 31 回（15%）。
- 0x704f3fb1：9/22 23:18〜23:20 の 2 分間に mWETH の借入を 7 回清算（1 回の返済 0.00017〜0.00048 WETH、担保は mUSDC）。
  同じ数分に 0xfa35cf1a・0x57fceb8d・0x3f50e78e・0x77722eaf・0xd2f6da09 も同じ市場で清算している → 1 つの急落で多数が奪い合う形。
- 0xfa35cf1a：mAERO の借入を 9/23 に 3 回（返済 2.6〜72 AERO）、mWETH も 1 回。小口を繰り返し拾う型。
- 大口：9/23 に 5.6 万ドル（mAERO、0x3623c921）、9/8 に 1.95 万ドル（mcbBTC、0xf00003bf）。
- ガス代と比べて：Base のガスは数セント。上の小口は 1 回の取り分が数ドル未満と見られ、手数料・滑りを引くとほぼゼロ。
- 速さ勝負か：急落の数分に 6 者以上が同じ市場で撃っている → 速い者が取る。

## 結論：取れない（規模が小さく、急落時は奪い合い）
Moonwell の単位は作らない。1 か月 213 回・41 者で分け合う規模で、live/limits.yaml の範囲でも上位に勝てる理由が無い。
