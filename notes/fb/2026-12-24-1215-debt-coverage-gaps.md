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

## Compound v2 型も測った（12:17、道具に足した。Σ totalBorrows × getUnderlyingPrice ÷ 1e36）
| 単位 | 見ている借金（ドル） | 市場全体（ドル） | 割合 | 見立て |
|---|---|---|---|---|
| fb_liq_mendi_linea | 57,833 | 198,409 | 0.291 | さかのぼり中（25,834,429 まで。下限 0）。「addresses x blocks exceeds」で断られる回がある |
| fb_liq_moonwell_op | 73,738 | 135,802 | 0.543 | さかのぼりは上限（130 万ブロック）まで読み終わり。古い借り手 約 6.2 万ドル分を知らない |
| fb_liq_benqi_avax | 23,045,508 | 26,358,600 | 0.874 | 約 331 万ドル分を知らない。さかのぼりは下限まで読み終わり |
| fb_liq_moonwell_base | 13,405,305 | 14,671,753 | 0.914 | 12-23 に全期間（62,954 人）を読み、20 ドル以上の 828 人を入れてある。残りの 127 万ドルは 20 ドル未満の人と、その後に増えた分の見込み（未確認） |

- 成績表に debt_total_usd が無くて測れなかった：fb_liq_comp2_manta_033f・fb_liq_moonwell_split_base・fb_liq_tectonic_cro。
- Avalanche の Benqi：公開ノードは古い Borrow のログ（95,000,000・80,000,000・50,000,000 から 2,000 ブロック）を HTTP 403 で断った。BSC と同じく鍵付きの提供元が要る。
- BSC の cb06：公開ノードは古い Borrow のログを 2,000〜50,000 ブロックのどの幅でも「limit exceeded」で断った（117,000,000・100,000,000・80,000,000・71,000,000 から）。鍵付きの提供元が要る（researcher の「鍵付き RPC」の件に材料として渡す）。

- 12:21 に Aave v2 型の並びも道具に足した：Avalanche の 3 単位（fb_liq_aave2_avax・aave2_curve_avax・aave2v3_avax）は 1,251,0xx ÷ 1,251,371 ドル＝1.000（穴なし。固定金利の借金は数えていない）。測れなかったのは zkCronos の Amply（Multicall3 の呼び出しが通らない）と、成績表に debt_total_usd が無い Aave v2 型（Ethereum・Polygon）。
- Morpho の fb_liq_morpho_monad は別の形の穴：AUSD 建ての 2 市場（借金 8,621,777＋2,322,794 枚）をドルに数えていなかった。**前**：market_debt_usd 7,398,959・unpriced_borrowers 5（6 人中）。**後**：AUSD（symbol・decimals＝6 を公開ノードで確かめた）を 1 枚 1 ドルに足した（6e63eb56e）。サーバーの後の値は未確認。借り手は 6 人・284 万ドルしか知らず、借金の 約 85% の持ち主が見えていない（builder-fable-pc が契約つきに作り直す中で見る）。

- Monad の Euler（fb_liq_euler_monad、成績表だけで測れる）：借りる金庫 31 のうち AUSD・USDC 建ての上位 5 つの借金は 10,754,107＋3,499,944＋1,259,180＋1,070,664＋36,978＝約 1,662 万枚。知っている借り手は 5 人・40,953 ドル＝**約 0.2%**。さかのぼりは 2,000 万ブロックのうち 875,248 まで（進行中。古いブロックは中継の先のノードに断られる回がある）。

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
3. 道具を Aave v2 型・Morpho（market の totalBorrowAssets）・Euler へ広げ、残りの単位を測る（Compound 型は 12:17 に足した）。fb_liq_benqi_avax の 331 万ドルは、古い借り手の読み（Moonwell の 12-23 と同じやり方）を頼むか決める。
4. BSC の cb06：古いログを持つ提供元が要る（残り 4,700 万ブロック）。requests/rpc に出せる量か、下限を決める。

## 12:33 の追記
- 作り手（builder-fable-pc、c797889e8）が fb_liq_morpho_monad を契約つき（live/、未審査）にした。試算できる市場 0／13 → 3／13（WMON・WBTC・WETH。借金では USDC 建ての 約 0.77%）。大きい 2 市場（PT-USDat 731 万 USDC・strUSD 862 万 AUSD）は売り場が無く、数えるだけのまま。詳しくは fb/2026-12-24-1215-fb_liq_morpho_monad。
- 借り手の穴の依頼：`earner-fable-20261224-1233-monad-morpho-borrowers-1〜3`（Monad の Morpho の Borrow、124,480,000〜133,479,999 を 1,000 ブロックずつ、計 9,000 呼び出し）。答えの借り手を単位の種に足す。それより古い 約 1,100 万ブロックは答えを見てから。
- 作り手の clone ではテスト 10 件が落ちたが、取り込んだ後のこの clone（earner-fable）で tests/ 308 ファイルを 9 組で流すと全部通った（12:32）。作り手の clone の側の改行（CRLF）の疑い。
