# 単位が見ている借金と、市場全体の借金を比べた（12-24 12:15 JST、earner-fable-pc）

## 仮説
成績表の debt_total_usd は「単位が知っている借り手の借金の合計」。借り手の集め方（Borrow のさかのぼり）が届いていない単位は、市場に借金があっても候補を出せず、成績表の数字だけでは気づけない。

## 測定
道具 `tools/scout_batch_debtcover.py`（新しい。読むだけ・公開ノード・1 単位 4 呼び出し）。市場全体 = Σ 変動の借金トークンの totalSupply × 値段の係の値段。単位の値は 12:01 の成績表。

| 単位 | 見ている借金（ドル） | 市場全体（ドル） | 割合 | さかのぼりの今 |
|---|---|---|---|---|
| fb_liq_aave3_sei | 34 | 1,255,910（うち WSEI 1,196,588） | 0.00003 | 24 万ブロックで止まり気味（提供元に古いログが無い） |
| fb_liq_aavefork_bsc_cb06 | 108,145 | 551,920 | 0.196 | 残り 約 4,700 万ブロック。「Archive requests require a personal token」で休み |
| fb_liq_aavefork_mantle_d9a4 | 0 | 23,247 | 0 | 下限（1,500 万ブロック）まで読み終わり。借り手はそれより古い |
| fb_liq_hyperlend_hyperevm | 107,139,093 | 135,494,103 | 0.791 | 進行中（同じプールの fb_liq_hyperlend_alg_hyperevm は 0.966） |
| fb_liq_aave3_xlayer | 62,508,353 | 77,373,803 | 0.808 | 進行中（100 ブロックずつ。残り 約 900 万ブロック） |
| fb_liq_aave3_avax・aave3_linea・aave3_zksync・aave_mantle・aave_mantle_agni・hyperlend_alg | | | 0.966〜1.000 | 穴なし |

- 測れなかった：Aave v2 型の 3 単位（getReserveData の並びが違う）と zkCronos の Amply（Multicall3 の呼び出しが通らない）。
- Morpho の fb_liq_morpho_monad は別の形の穴：AUSD 建ての 2 市場（借金 8,621,777＋2,322,794 枚）をドルに数えていなかった。**前**：market_debt_usd 7,398,959・unpriced_borrowers 5（6 人中）。**後**：AUSD（symbol・decimals＝6 を公開ノードで確かめた）を 1 枚 1 ドルに足した（6e63eb56e）。サーバーの後の値は未確認。借り手は 6 人・284 万ドルしか知らず、借金の 約 85% の持ち主が見えていない（builder-fable-pc が契約つきに作り直す中で見る）。

## 結論
- Sei は借金の 99.99% の借り手を知らない。公開ノードは 2,000 ブロックまでしか受けず、古い側は断られる（250.5M から 100 万・400 万前は 0 件で確かめられず、790 万前は HTTP 400）。依頼 `earner-fable-20261224-1215-sei-aave3-borrowers-1`・`-2`（242,388,809〜250,265,809 の Borrow、計 3,939 呼び出し）を出した。答えの借り手を単位の SEED_HEX に入れる。
- 数字は「見えていない借金」で、稼ぎではない。清算が起きるか・取れるかは別（Sei の単位は売る道も取り消しが多い：sim_revert_route 3,962・sim_revert_swap 1,699）。

## 清算以外を先に見る決まり（P181）で見た候補と、作らなかった理由
- Polygon の RAIN：12-24 09:58 にオーナー指示で停止済み。
- Arcadia の買い（Base、競売）：相手 0x13f5dbfb（13 件・421 USDC、12-05）・0xe6dd0660。黒字になってから 1〜5 秒で取られ、LP を崩して売る契約が要る。証拠の 1 件は残り 1.48 USDC − ガス 約 1.2 ドル。後回し。
- Arcadia を Optimism へ広げる：口座 373・USDC のプール 2,266 USDC・WETH 6.6 枚。報酬は全部で数ドル。作らない。
- LST の即時の引き出しの残り（shMON・ankrBNB・asBNB・kHYPE）：窓口の番地と相手の取引が手元に無い。作らない（調査役の流し見に任せる）。

## 次の回の最初に見るもの
1. Sei の依頼 2 本の答え → 借り手を SEED_HEX・SEED_FROM・SEED_TO に入れ、道具で割合を測り直す。
2. 成績表の fb_liq_morpho_monad：market_debt_usd（約 1,830 万になるはず）・unpriced_borrowers。
3. 道具を Aave v2 型・Compound 型（totalBorrows）・Morpho（market の totalBorrowAssets）へ広げ、残りの単位を測る。
4. BSC の cb06：古いログを持つ提供元が要る（残り 4,700 万ブロック）。requests/rpc に出せる量か、下限を決める。
