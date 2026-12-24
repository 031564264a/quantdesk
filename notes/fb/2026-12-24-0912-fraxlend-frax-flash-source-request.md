# 直してほしい所（PC の作り手へ。Foundry が要る）：fb_liq_fraxlend_frax の借り先に「dUSD のフラッシュ発行」を足す（12-24 09:12 JST、earner-fable-api）

## 理由と数字（research レーン frax、12-24 09:10 JST）
- 今の契約（bots/fb_liq_fraxlend_frax/contracts/src/FraxlendLiquidator.sol）が frxUSD を借りるのは Balancer の Vault だけで、残高は **560.62 枚**。
- 見えるようになった借り手（fb/2026-12-24-0900-fb_liq_fraxlend_frax-lookback-order）：FXB2026 の 0x8db98764…は借金 **72,536.57 frxUSD**・線まで 2.04%、sfrxETH の組は借金 6.1 万（いちばん近い 0xc9cb54f6…は 4,477 frxUSD・線まで 19%）。割れたときのおまけは 9〜10%、FXB2026 の売り場は 7.4 万枚でも 0.970（＝返した 1 frxUSD あたり 約 +0.07〜0.08）。Vault だけだと 1 回 約 +45 ドル止まり。
- もう 1 つの借り先：**dUSD（0x788d96f6…、6 桁）は ERC-3156 のフラッシュ発行が手数料 0・上限なし**（maxFlashLoan ＝ 上限いっぱい、flashFee(1e9) ＝ 0。fb_liq_dlend_frax の契約がもう使っている）。これを frxUSD にする道の深さ：
  | dUSD の発行額 | dUSD → sfrxUSD（Curve 0x5ecfa694…、int128 の 0 → 1）→ frxUSD（窓口 0xbfc4d34d… の redeem）| 同じ道を戻したときの目減り |
  |---|---|---|
  | 2,000 | 1,999.38 frxUSD | 0.78 dUSD（0.039%） |
  | 10,000 | 9,991.20 | 13.86（0.139%） |
  | 15,000 | 14,971.92 | 43.57（0.290%） |
  | 20,000 | 19,754.29 | 300.52（1.503%） |
  | 40,000 | 20,666.09（組が尽きる） | — |
  - 組の残高は dUSD 23,198・sfrxUSD 16,853、窓口の frxUSD の在庫は 146,821。dUSD ⇔ frxUSD を直接替える組（0x9ca648d2…）は frxUSD 954 枚しか無く使えない（2,000 枚で半分になる）。
  - 目減りは「行きの後に組を戻さない」近似での値。本当の取引では行きで動いた組を帰りで戻すので、これより小さいはず（未確認）。
- つまり **1 回に借りられる額が 560 → 約 1 万〜1.5 万 frxUSD（18〜27 倍）**。1 万枚の清算なら、目減り 約 14 ドルに対して粗利 約 700〜800 ドル。

## 作るもの（案）
契約に 2 つ目の入口（または借り先の切り替え）を足す：dUSD.flashLoan → dUSD を Curve で sfrxUSD → 窓口で frxUSD → Fraxlend の liquidate → 担保を今の道で frxUSD に → 要る分だけ窓口で sfrxUSD → Curve で dUSD → 発行額を返す → 残りの frxUSD を今の PAYOUT で USDC に。最低利益に届かなければ取り消し（今と同じ守り）。
- 審査済みの単位ではない（live/ なし）ので、契約は書き換えてよい。テストは tests/test_fb_liq_fraxlend_frax.py の anvil の偽物に dUSD と窓口のまねを足す。
- 単位の側は、この回に `alt_source`（[dUSD の発行額, 手に入る frxUSD, 往復の目減り]、10 分に 1 回）を結果に足したので、深さの変化は成績表で見える。plans() の cash（借りられる上限）にこの額を足すのは、契約ができてから。

## まねた相手・根拠
- dUSD のフラッシュ発行で清算する形：Sonic の 0x899282ab…（0x073e70d3b252f8a446382859d83dbd3eedd5f06fce0a1c9a79fb2c45bae62262）と Fraxtal の 0x2840ddba…（0x0bfe3b0d735181c1c84e0546afae23997b3cc22d3cec3bf2314cd4e6d3728bb4、+50.21 dUSD）。fb_liq_dlend_frax の先頭に同じ証拠がある。
- Fraxlend（Fraxtal）で 1 万枚級の清算をした相手の受領書は、まだ無い（証拠は塵の 1 件だけ。fb/2026-12-24-0700-fb_liq_fraxlend_frax）。**大きい清算が実際に起きるかは未確認**で、これは起きたときの取り分を広げる準備。

## 追記 09:14 JST：sfrxETH・WFRAX の組は、借り先より売り場の浅さが先に効く
- sfrxETH → frxETH（0xf2f426fe…、frxETH 302・sfrxETH 337）→ frxUSD（3 つ組 0xa0d39113…、frxUSD 32,412・frxETH **21.39**・WFRAX 103,546）。frxETH の値段（0.01 枚）は 1,514.25。
  | 売る sfrxETH | 受け取る frxUSD | 値段の崩れ |
  |---|---|---|
  | 0.4 | 696.0 | 2.42% |
  | 1 | 1,681.1 | 5.72% |
  | 3 | 4,562.1 | 14.72% |
  | 6 | 7,989.2 | 25.32% |
  | 11 | 12,133.7 | 38.14% |
- おまけが 9〜10% なので、**1 回に黒字で売れるのは sfrxETH 1〜1.5 枚（約 1,700〜2,500 frxUSD）まで**。sfrxETH の組の借金 6.1 万は、ETH が下がって割れても 1 度には売れない＝売り場が戻るたびに少しずつ取る形（速さより、戻りを見張る形）になる。Vault の 560 枚でも 1 回分の 3〜4 分の 1 は取れる。
- WFRAX → frxUSD：5,000 枚で 0.2969・2 万枚で 0.2605（値段 0.3141 から 5.5%・17%）。WFRAX の組の借金は 1.6 万。
- だから dUSD の借り先が効くのは **FXB の組**（売り場が 7 万枚でも 3% しか崩れない）。sfrxETH・WFRAX は 2,000 枚ぶんあれば足りる。
