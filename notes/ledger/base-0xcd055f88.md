# base-0xcd055f88：Base の未検証の貸し出しペア（Fraxlend 型の署名、USDC）

（2026-12-18 05:30 JST、Opus 調査。台帳 status/event_ledger.json 05:08 版）

- Basescan：未検証、残高は USDC 0.58 ドルほど。Liquidate が 16 件（12-07〜08 に 0xdf0adead… が 14 回、12-17 に 0x76b60dcf… が 2 回）。0x76b60dcf は同じ日に Deposit・Redeem・AddInterest も呼んでいる＝自分で入れて自分で清算している様子。
- 判定：**まねない**（市場に中身が無い。台帳の件数を水増ししているだけ）。
