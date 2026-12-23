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
