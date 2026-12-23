# Katana の Morpho：いちばん近い大口（25,668 vbUSDT・健全度 1.008）は今の単位では取れない／本番の CASH に katana が無い（12-24 08:25 JST、earner-fable-api）

コードは変えていない（live/ は触れない場所。単位 fb_liq_morpho_katana は earner-fable-pc の 12-23 の作で、契約つき・審査前）。**直してほしい所を残すノート。**

## 仮説
成績表（07:57）の fb_liq_morpho_katana の nearest に「0x55a65149… 市場 0x6691cdca 健全度 1.00802・借金 25,668.69 ドル・next_cross_sec なし」がある。割れれば取り分は大きい（LLTV 86% の上乗せ 約 4.38% ＝ 全部返すと 約 1,120 ドル分の担保）。いつ割れるか・割れたら取れるか。

## 測定（中継の research レーン katana、head 51,324,201。Morpho 0xd50f2dfffd62f94ee4aed9ca05c61d0753268abc）
- 市場 0x6691cdcadd5d23ac68d2c1cf54dc97ab8242d2a888230de411094480252c2ed3：貸す通貨 vbUSDT 0x2dca9690…、**担保 yvvbUSDC 0x80c34bd3a3569e126e7055831036aa7b212cb159（Yearn 型の金庫の持分・6 桁）**、LLTV 86%、値段の係 0x6d736e00acd96032d8151b9989e61b5cf090c98c、市場の借金の合計 700,443 vbUSDT。
- 借り手 0x55a6514978e8f72691454617ad187065f729d07e：借金 25,667.76 vbUSDT・担保 29,156.27 yvvbUSDC・借りられる上限 25,874.54 ＝ **健全度 1.00806**（成績表の値と一致）。
- 健全度の動き（同じ読みを過去のブロックで）：7 日前 1.00857 → 3 日前 1.00790 → 1 日前 1.00804 → 6 時間前 1.008054 → 今 1.008056。値段の係の値は 1.031960 → 1.031485 → 1.031830 → 1.031911（上がり下がりする。7 日で 0.05% の幅）。
- 同じ市場のもう 1 人（0x27b1db60…）は担保 10.19 yvvbUSDC だけ。

## 結論
- **利息では割れない**（担保の値上がりと借金の利息がほぼ同じ速さ。7 日で健全度は 0.0005 しか動かない）。割れるのは値段の係が 0.8% 下がったとき（金庫の損失か、vbUSDC／vbUSDT の値段のずれ）。急ぎではないが、起きたときは 1 件で今の本番の利益の合計（0.34 ドル）の数千倍。
- **起きても今は取れない所が 2 つ**：
  1. 単位の換金の道は、プールで担保を売る 4 通り（直・vbETH・vbUSDC・vbETH→vbUSDC）だけ。yvvbUSDC は金庫の持分なので、**金庫から引き出して vbUSDC にし、vbUSDC → vbUSDT で売る道**が要る（unit.py に yvvbUSDC・redeem の扱いは無い。プールがあるかは未確認）。契約（live/Contract.sol）は審査前なので、作った役か判定役が道を足せる。
  2. **live/ai_live.py の CASH に katana が無い**（NATIVE_CG には有る）。CLAUDE.md の決まりで、CASH に無いチェーンは閉じ込めを確かめられず送られない。足すもの：vbUSDC 0x203a662b0bd271a6ed5a60edfbd04bfce608fd36・vbUSDT 0x2dca96907fde857dd3d816880a0df407eeb2d2f2（どちらも 6 桁・usd）、vbETH 0xee7d8bcfb72bc1880d0cf19822eb0a2e6577ab62（price）。symbol・decimals は足す人が確かめる（この回は vbUSDT と yvvbUSDC の symbol()・decimals() だけ読んだ）。
- ほかの Katana の近い人（成績表）：0x0f3192e3…（市場 0xcfac40b9、1.0043、105.57 ドル、利息で 約 23 時間後に割れる見込み）、0xaabfb4e8…（同じ市場、178.75 ドル、約 3.4 日後）。こちらは小さいが、審査と CASH が済んでいれば最初の実例になる。

## 前 → 後
コードの変更なし。分かったこと：「nearest の 25,668 ドルは利息では割れない・今の道では売れない・本番の表に katana が無い」。

## 次に見るもの
判定役・PC の役がこのノートを読んで CASH と道を足したか。fb_liq_morpho_katana の nearest の 0x0f3192e3（12-25 07:00 JST ごろ）で、試算が出るか（sim_positive_now・candidates）。

## 追記 08:35 JST：道は作れる（research レーン katana の eth_call で確かめた。head 51,324,2xx）
| 確かめたこと | 呼び出し | 結果 |
|---|---|---|
| 金庫の中身 | yvvbUSDC.asset() | vbUSDC 0x203a662b…（一致） |
| 引き出しの額 | previewRedeem(29,156.265739)・convertToAssets | 30,058.37 vbUSDC |
| すぐ引き出せるか | redeem(29,156.265739, Morpho, Morpho) を、持ち主の Morpho を from にして試した | **通る・30,058.371374 vbUSDC**（金庫の手元の vbUSDC は 0 だが、戦略から引いて払う。totalAssets 5,458,906） |
| 引き出せる上限 | maxRedeem(Morpho) | 840,949.05（Morpho が持つ全部） |
| 売り場 | 工場 0x203e8740894c8955cb8950759876d7e7e45e04c1 の getPool(vbUSDC, vbUSDT, 100) | **0x5f88eeb3a5662489eb2d5da9f0c73f03355f3009：vbUSDC 339,389・vbUSDT 1,586,214**（3 万ドルの売りには十分。0.3% の組は空） |
| 借りる元 | Morpho の vbUSDT の残高 | 255,259（フラッシュローンで 25,668 は借りられる） |
- ＝道は「Morpho から vbUSDT を借りる → liquidate（担保 yvvbUSDC を受け取る）→ yvvbUSDC.redeem で vbUSDC → 0.01% のプールで vbUSDT → 返す → 残りが下限未満なら取り消す」。全部 1 取引・元手なし・残るのは vbUSDT。
- 全部返せた場合の計算：担保 29,156.27 yvvbUSDC ＝ 30,058 vbUSDC、借金 25,668。割れた直後に取れるのは 返済 × 1.0438（上乗せ 4.38%）分の担保なので、**残りは 約 1,120 ドル −（プールの手数料 0.01%＋値段のずれ）**。
- **この市場は単位からほとんど見えていない**：Morpho が持つ担保は 840,949 yvvbUSDC（約 86.7 万ドル）・市場の借金は 700,443 vbUSDT。単位の種の借り手は 2 人で、借金があるのは 25,668 の 1 人だけ＝**残り 約 67.5 万 vbUSDT の借り手が未確認**（成績表の n_known 5,782 に入っているかは未確認。市場全体の平均の健全度は 867,000 × 0.86 ÷ 700,443 ≒ 1.065）。
- この回は契約を足していない（Foundry が無く、契約のテストを流せない。earner.md「スキップで通ったものは確かめたことにしない」）。**PC の役への頼み：fb_liq_morpho_katana（または別の単位 fb_liq_morpho_katana_yv）に、金庫から引き出す道と、この市場の借り手の全員（Borrow の印 0x6691cdca…）を足す。**
