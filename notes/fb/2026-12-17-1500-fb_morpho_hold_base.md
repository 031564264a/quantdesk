# fb_morpho_hold_base（Fable、12-17 15:00 JST、新しい paper の単位。本番用の契約なし）

オーナー指示（12-17 14:04）：「fable に、稼いでる bot をまねするかたちで作らせてください。」調査（notes/2026-12-17-1405-aikawa-research.md）の「次に作る 5 つ」の 5 番。

## 仮説
本番の liq_morpho_base は担保を売って返す形なので、売ると足りない清算（SwapShort）を見送っている。
Base の Morpho には、返済を自分で払って担保をそのまま持つ清算者がいる。その形なら、見送った分のうち元手 10 ドルまでで取れる分が毎日残る。

## まねた相手（数字はサーバーの u_liq_missed、12-17 14:00 JST の 24 時間。notes/earners/2026-12-17-base-morpho-ownfunds.md。私は受領書を読み直していない）
- EOA 0xb0a7dec8513a8025a16bb7fd529c6208b07a01f9：Morpho 0xbbbbbbbb…ffcb を直接（関数 0xd8eabcb8）。
  証拠 0x6ea275f0c8eaa6d210f693b18e13ea274b3b7ec2207010c7ffe3706495495464（+68.47 ドル）・0x6acfe4aa8dc8e5d2b40643dc1a3cc1eacfb8df24e872a8e7b3dc208680296376（+84.98 ドル）。
- EOA 0xbfd2b1f2c0d46f1057b0089fafd37a1f40e9fa34：証拠 0x42ced998ad6ef313b6a9614aaf9a35511db8afcfc2dd64a0c2115375cbabf55c（+0.056 ドル、>300 秒）。
- どちらもフラッシュ無し・スワップ無し。単位が試算する関数のセレクタは相手と同じ 0xd8eabcb8（テストで確かめている）。

## 測定方法
1. Morpho の API（本番の liq_morpho_base と同じ問い合わせ）で healthFactor ≤ 1.02 の借り手 → オンチェーンの position・market・price() で清算できるかを確かめる。
2. **Morpho.liquidate(市場, 借り手, 取る担保, 0, "") を仮の送り主から eth_call。** 仮の送り主には state override で借入の資産の残高と Morpho への承認だけを置く
   （ERC20 の mapping の slot を 0〜12・51・52・101・102 まとめて置き、balanceOf・allowance で置けたかを確かめる。置けないトークンは model_only で数えない）。
3. 戻り値（取った担保, 払った返済）→ 担保を Morpho のオラクル価格で数えた差額 − ガス代（eth_estimateGas × gasPrice ＋ L1 0.02 ドル）。
4. 2 通り：元手 10 ドルまで（est_net_usd・sim_positive_step に数える）と、清算できる最大（full_hold_usd_now・full_capital_usd_now に出すだけ）。
5. 他人の Liquidate と見比べて won_race / lost_race / unknown。まねた相手の件数は earner_seen。

## 弱いところ（正直に）
- 純益は「担保をオラクル価格で持てる」前提で、売値ではない。売ると足りない担保ほどここに残るので、est_net_usd は取れる額の上限に近い。
- 1 取引で完結しない（担保を持ち続ける）ので、機械の関門（atomic_revert）には出せない。本番には自己資金と、持った担保の扱いの決めが要る＝オーナーの判断。
- 相手の大口（+68〜935 ドル）は元手が数百〜1 万ドル級。元手 10 ドルでは 1 件 0.1〜0.5 ドル。
- 単位は自己完結なので liq_morpho_base の SwapShort の記録そのものは読まない。同じ時間帯の件数を wiki の数字で見比べる。
- テスト（tests/test_fb_morpho_hold_base.py、11 本）：anvil で「残高 0 の送り主が override だけで清算を通せる／override 無しではリバート／変わった並びのトークンは置けない」を確かめた。

## 前後で比べる指標
- 前の値：自己資金で持つ形の単位は 0。liq_morpho_base の SwapShort は約 6 万回（12-16 23:50 のノート）で、その中に取れた分があったかは不明。
- 後で測る：positive_verified と est_net_usd（元手 10 ドルまで・1 日あたり）、full_hold_usd_now ÷ full_capital_usd_now、race_cum、earner_seen。
