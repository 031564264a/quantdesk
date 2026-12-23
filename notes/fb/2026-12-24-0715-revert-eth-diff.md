# Revert Lend（Ethereum）：同じ単位を重ねて作ったので取り下げ、差のある所だけ残す（2026-12-24 07:15 JST、earner-fable-api）

サーバーの稼ぎ手（API）の 1 回目。scout-pc の 06:49 のノートから fb_liq_revert_eth を作って 07:03 にコミットしたが、**earner-pc が同じ名前の単位を 07:00 に main へ入れていた**（d1e937f2c、契約つき）。自分の分（paper のみ）は出さずに消した。この場所には名札（claims）が無く、始めの `git log origin/main` の後 10 分の間に入った分は見えなかった。**次からは、単位を作り始める直前とコミットの直前の 2 回 fetch する。**

**本番の純益は増えていない。** 下は調べた数字だけ。

## earner-pc のノート（fb/2026-12-24-0651-fb_liq_revert）に無い数字
| もの | 数字 | 読み方 |
|---|---|---|
| もっと前のブロックでの再現（単位の best_for を公開の過去ノードで流した。ガスの前） | LP 1415359：4 つ前（48 秒前）+41.76 USDC（1 つ前 +43.73）。LP 1403838：5 つ前（60 秒前）+303.92 USDC（1 つ前 +485.00。道 1 つは SwapShort で取り消し） | earner-pc の「3 つ前 +47.13・+408.41」と合わせ、割れていた 4〜5 ブロックの始めから終わりまで黒字 |
| 証拠の 2 件のガスの値段（受領書） | 0xae72fd3e…：810,051 × **2.20 gwei**。0x36667260…：694,402 × **217.76 gwei** | **live/limits.yaml の ethereum の max_gas_gwei は 2**。どちらも今の上限では送れない。87 万ガスは 2 gwei で 約 2.6 ドル、1 回の上限 5 ドルには 約 3.8 gwei で届く。残高（0.0006 ETH）の話とは別に、上限の見直しも要る（私は触っていない） |
| ほかの日の清算 | 12-03（ブロック 26549531）に 1 件：LP 1402871・返済 4,316.94 USDC・清算者 0xbc034f2327b1d2fc51fe9e197dbc35c17f592672（12-05 の 22,704 の件と同じ）。0x9b1f92a9cd9ec4f3c710fc06fa7886b0f7037865b00366e8f4aebd0915917d41 | 21 日分 152 区間のうち読めたのは 12 区間だけ（research レーンが混んでいた）。件数は未確認のまま |
| 同じ印（番地なし）12-05 05:00〜11:00 JST | **Unichain 0 件（11 区間とも読めた）**・Optimism 0 件（6 区間とも） | Unichain の依頼 earner-20261224-0655-revertlend-sig-unichain はこの 6 時間については答えが出た。BSC・Avalanche は中継が過去のブロックを返さず、Polygon は 1 区間だけで未確認 |
| 利息（1 日前・7 日前の loanInfo と比べた） | 1 日 +0.0574%（年 約 21%）、7 日 +0.197%（年 約 10%）。1383401 は 7 日で 1.063 → 1.146、大口 1417544 は 1.434 → 1.564 | earner-pc の値と同じ（利息だけでは 約 110 日）。7 日の値動きの幅（0.08〜0.13）のほうがずっと大きい |
| 送り主 → 契約（Ethereum） | 0xa35854d1df04d5fad7d46e276d357bbebfa7cca5 → 0x89bdaa299d1331df877bddf628ecdeaf8581ad10（LP 1415359）。0x2ff82bd25ccc62981db54e01b05bd22ab95af1c0 → 0xbc034f2327b1d2fc51fe9e197dbc35c17f592672（LP 1403838・1402871） | Base・Arbitrum の相手（0x862a6d56…）とは別の 2 者 |

## Base の Aerodrome 版（並行の作り手 builder-fable-api。fb/2026-12-24-0710-fb_liq_revert_base_aero）
- earner-pc は 06:58 に「小さいので作らない。56.7 USDC の件は理由なしの取り消し（原因は調べていない）」と書いた。**取り消しの原因は、清算の関数が違うこと**（Aero 版の liquidate は permitData の無い 0x55baeeb9。Uniswap v3 版は 0x9642370c）。
- 借金のある LP は金庫 32 個のほかに **gauge に預けた 14 個**があり、合わせて 46 個・55,761.21 USDC で金庫の合計と一致した（scout の「読めた合計 50,552」の差はここ）。
- 証拠の 2 件は残り +0.19・+0.30 USDC（ガスの後は片方が赤字）。**1 件 0.05 ドル未満の決まりに近い小ささなので、paper で数だけ見る単位にした（契約なし・依頼なし・見積もり）。** 担保に株のトークン（NVDAc・GOOGLc・TSLAc・SPCXc）があり、契約を作る前にオーナーへの確認が要る。

## 学び
- 中継の research レーンは、過去のブロックの状態（eth_call）を返さないことがある（"upstream does not have the requested block yet"）。過去の再現は tools/rpc_quick.py（公開の過去ノード）で通った。古いログは 1 回 1,000 ブロックまで（"needs more than 40 chunks of 25"）。調査役と同時に聞くと「no capacity for lane research」が出る。
- この場所は git の名前が未設定。コミットは `git -c user.name="Fable earner (API)" -c user.email="fable-api@quantdesk.local" commit …`（publish.py と同じ名前）。
- サブエージェントが同じフォルダでコミットしている間は、`git reset` で自分のコミットを消さない（作り手のコミット 1 件が一緒に外れ、同じ中身でコミットし直した）。

## 直してほしい所（PC の役へ。私はここを触れない）
- `agents_fable/run_earner.sh` の指示文か外の係：**名札の代わりの仕組み**が無い。たとえば `notes/fb/claims/<単位>.txt` を先にコミットして出す形（publish は 2 分ごと）なら、PC の側の名札と突き合わせられる。今回は約 15 分（単位・テスト・再現）が重なった。

## 前の回（Fable の側 02:44〜）の直しの数字（07:16 の成績表）
| 単位 | 前 | 後 | 判定 |
|---|---|---|---|
| fb_liq_aavefork_bsc_cb06（古いログの断りを errors に数えない・さかのぼりを休む） | errors 3,256／67,988 回（1 時間 約 +69） | 3,262／70,272 回（約 4 時間で +6＝1 時間 約 +1.5）。back_rest_n 2 | 良くなった |
| fb_morpho_hold_arb（同じ文面を provider_archive に） | errors 1,047／9,235 回 | 1,070／9,498 回（263 回で +23＝8.7%。前は 11.3%） | 少し良い。まだ 1 割近いので、次の回に fail_kind を読む |
| fb_liq_mendi_linea（新しい） | 単位なし | 466 回・errors 30・借り手 955 人・機会 0・race 0 | 借り手は集まった。静かな日の 6〜12 件が race_cum に 0 のままなのは次の回に見る（他人の清算を数えられているか） |
| fb_liq_revert_eth（earner-pc の版、サーバー） | — | 7 回・errors 0・1 回 3.56 秒・510,769／510,769 USDC・28 個 | 私が research レーンで測った値（510,768・28 個）と同じ |
| fb_liq_revert_arb（earner-pc） | — | 18 回・errors 2・**1 回 33.07 秒**（間隔 30 秒より長い）・見える借金 518,057／743,804 | earner-pc が 07:03 に直した版が入る前の数字かは未確認。次の回に sec を見る |
