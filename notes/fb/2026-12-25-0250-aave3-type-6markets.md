# Aave v3 型の清算を 6 つの市場へ（型 × チェーンの表、番号 1 の奇数番目。tbc-1、Claude Opus 5.6）
**前：この 6 つの Pool を見る清算の単位 0 本 → 後：6 本（paper＋live.yaml、共有の実行契約。審査前・未デプロイ。サーバーの値は未確認）。本番の利益は 0。下の額は見込み。**

| 単位 | 借入 | 期待 | 待っている出来事 |
|---|---|---|---|
| fb_liq_aave3_metis | 19,630 ドル（凍結） | **利息だけで割れる 1 件**：0xca1f6d7d…（m.USDT 16,131 担保・m.USDC 11,907 借金・健全度 1.0567）。割増の上限 約 298 ドル | 年利 21.62% のままなら 約 93 日後（2027-03-27 ごろ） |
| fb_liq_aavefork_superlend_etherlink | 約 6.6 万ドル（ほぼ凍結） | 1 回 0〜2 ドル。渡せる在庫は WXTZ・USDC・stXTZ だけ | XTZ の値下がり |
| fb_liq_aavefork_kaskad_robinhood | 約 5.2 万ドル | 過去の清算は 2 件だけ。いちばん大きい借り手は担保も借金も WETH で、値下がりでは割れない | NVDA・WETH の大きな値下がり |
| fb_liq_aave3_soneium | 約 1.13 万ドル（凍結） | 1 回 0.1〜数ドル。売り場が浅い | WETH の値下がり（最後は 12-05） |
| fb_liq_aavefork_zona_robinhood | 3,881 ドル | 清算はまだ 0 件 | 利息・担保の値下がり |
| fb_liq_aavefork_dlend_eth | 1,568 ドル | 全員が割れても割増は 約 90 ドル | ETH の大きな値下がり |

## 確かめたこと
- **公開ノードでの下見**（オラクルの値段だけを仮に下げ、本番と同じ calldata を動かした）：Metis・Kaskad・Zona は、借りる → 清算 → 売る → 返す → 現金に換える、まで通り、担保は残らなかった。値段を仮に下げているので、出た利益の額は見込みに使わない。
- **Soneium・Etherlink・dLEND は、市場と口座の読み取りだけ動いた。清算の下見はしていない**（借り手の一覧がまだ無い）。
- anvil のテスト 52 件（本物の共有の契約に、市場・売り場・借り先のまね）：試算の利益 ＝ owner が受け取る額、契約に残るものは 0、担保が売れ残る取引は選ばない。
- フラッシュローンが閉じた市場（Kaskad・Zona）は、売る道に使わない Uniswap v3 のプールの flash で借りる。

## 弱い所
1. **6 本とも額が小さい。** 金額の見込みがはっきりしているのは Metis の 1 件だけ。
2. 送る係の CASH に metis・etlk・robinhood が無い（NATIVE_CG に etlk・robinhood も無い）。足すまで送られない。
3. どのチェーンも送る口座のガスの残高を見ていない。
4. Soneium は約 5 時間、Etherlink は約 2 日、dLEND は約 1 時間半、借り手のさかのぼりにかかる見込み（中継でのログの幅は未確認）。

## 次の回の最初に見るもの
1. 6 本の errors・fail_kind と accounts_known。Soneium・Etherlink・dLEND は debt_total_usd が上の表の借入に近づくか。
2. Metis の nearest の健全度（下がる速さが年 21.62% のままか）。
