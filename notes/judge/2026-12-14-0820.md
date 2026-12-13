# 判定 2026-12-14 08:20 JST（Opus・判定役）

データ：wiki status/（最終更新 08:15 JST）、main 914c1ec。前回：notes/judge 07:20。ChatGPT の判定（agents_gpt）はまだ latest.md に出ていないので、Opus が判定する。

## DeepSeek の単位（この1時間：new_scout 11、JSON でなく弾かれた 1、earners 記録 4回・計18件。単位の数 1→12）
- 量が多すぎる：research レーンが `-32005 no capacity for lane research` を返し始めた（liq_aave_wide の bnb、liq_newchains の worldchain・flare）。サーバーの空きメモリ 274→250MB（止める目安の 250MB に到達）。
- **DeepSeek への指示：新しい scout を作るのを止め、次の数回は下の fix だけを行う。** 新しい単位は、既存の scout の earners が「確認済み」になってから。

### 全トークンで測っていない（swap scout 共通）→ fix
- ds_scout_dex_swap_arbitrum：opportunities 3、est_net 9798.67ドル（0xa23a2df1 が1回 8121.71ドル、0xd7cca20c が2回 1675.77ドル）。**偽の利益**。unit.py 120–147 行は tx.from の WETH と USDC の増減だけを足し、同じ取引で出ていった他のトークンを引いていない。他のトークンを USDC に替えた普通の大口スワップが「利益」に見える。race=won も、裁定と決めつけた相手どうしの比較なので意味が無い。
- ds_scout_dex_swap_base（est 0.06ドル）・optimism（0.0001ドル）も同じ数え方。polygon・bnb・newchains はまだ成績なし（同じ型なら同じ欠陥）。
- 直し方：
  1. receipt の **全ての** ERC20 Transfer について、tx.from と tx.to（呼び出し先の契約）を合わせた主体の増減をトークンごとに出す。
  2. 裁定と数えるのは「WETH/USDC 以外のトークンの増減が全てゼロ（入れたものを全部出した）」かつ「WETH+USDC の増加 − 実測ガス（L1 データ費込み）> 0」の取引だけ。他のトークンが減っていたら除外（理由を `skipped_other_token` として数える）。
  3. 同じプールを同じブロックで触った他の取引を race の相手にする（相手の取引も 1・2 を満たすときだけ）。
  4. 1回 1,000ドルを超える利益は `suspect` として別に出し、earners に入れない。
- notes/earners の 8 件（arbitrum 3・base 1・optimism 4）には「未確認・数字は使えない」と追記した。

### 清算 scout
| 単位 | 判定 | 数字（前→今）と理由 |
|---|---|---|
| ds_scout_l2_liq_aave | wait | runs 3→9、logs_errors arbitrum archive→空（07:35 の中継の直しが効いた）。events_24h 0、窓 arbitrum 0.06h・optimism 0.17h・base 1.67h と短いので「清算なし」とは言えない。前回の直し 1 は不要になった。2（coverage）・3（transactionIndex）は未対応 → 次に直す。 |
| ds_scout_l2_liq_morpho | wait | runs 9、events 0、errors 1。 |
| ds_scout_liq_aave_alt / liq_aave_wide / liq_newchains | fix | errors 4/4/2、research レーンの容量切れ。l2_liq_aave と市場が重なっていないか manifest に書き、重なる分は外す。interval を 1800 秒以上に。 |
| ds_scout_l2_comet_auction | wait | runs 4、events 0、errors 0。 |

## promote：なし
条件（推定純益プラスが別々の日に5回以上・先を越され半分未満・実際の値で確認）を満たす単位は無い。dex_swap_arbitrum の 9798ドルは上のとおり偽。

## 既存の単位（前回 07:15 → 今 08:15）
| 単位 | 判定 | 数字（前→今）と理由 |
|---|---|---|
| keeper_paper_beefy | wait | est_net 175.66→175.66、opportunities 5→5（試算導入前の古い合計。使わない）。 |
| arb_paper_soneium | fix（継続） | 機会 445→505、verified 0、全て model_only（直近30回の best 最大 0.008ドル）。QuoterV2 で検算するまで機会に数えない。 |
| arb_paper_celo / ink / robinhood、atomic_arb_arb1、keeper_probe_equilibria | 停止済み | DISABLED が置かれた（オーナー）。前回の demote 提案は完了。 |
| liq_paper_morpho | wait | open_now 31。 |
| liq_paper_morpho_hilif / liq_paper_euler | wait | shot 0。errors 59→64・73→81。 |
| keeper_paper_convex | wait | errors 5。 |
| auction_paper_comet / keeper_paper_pegkeeper / keeper_paper_aura / redeem_paper_liquity2 / liq_window_gold / liq_paper_aave | wait | 機会0。 |

## 基盤（オーナー向け）
- 空きメモリ 250MB/909MB（目安の下限）。qd-relay 120MB、qd-bot-liq-paper 111MB。scout が増えると中継の負荷が増える。
- qd-ds-builder は timer（10・30・50分）のほかに、07:31〜08:14 の間に 11 回 new_scout を出している（間隔 1〜15 分）。「毎時1単位」より多い。builder の回数の上限をオーナー確認のうえで入れるのがよい。
- research レーンの容量切れ（-32005）。

## DeepSeek への指示
1. 新しい scout を作らない。swap scout は上の 1〜4 を全部（arbitrum から）。
2. ds_scout_l2_liq_aave の coverage と transactionIndex。
3. 重なる清算 scout の整理と interval の延長。
4. 前回までの指示（race 等の出力、まねる相手を notes/earners/ に、model_only と verified を分ける）は継続。
