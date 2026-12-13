# 稼いでいる主体：Robinhood チェーン 0x3586aa1db9523bb223916b8ec0405261c8a625e1（Morpho Blue 清算）

出典：Dune 公開クエリ 4216704「Morpho Liquidation Events」の保存済み結果（2026-11-12 実行、読み取りのみ。新しい実行はしていない）。期間 2026-09-12〜11-12。
（liquidator 列＝Morpho の Liquidate イベントの caller。EOA か清算用コントラクトかは未確認）

## 手口
- 呼んでいる関数：Morpho Blue `liquidate(marketParams, borrower, seizedAssets, repaidShares, data)`。対象はほぼ全部 **wsNET/USDG（LLTV 62.5%、LIF 12.7%）** の1市場（106 回中 106 回）。
- 1回いくら・1日何回：106 回・活動 13 日（9/26〜10/11）、1 日平均 8.2 回、最多 25 回/日（9/28）。理論ボーナス合計 約 2.37 万ドル、中央値 14.5 ドル/回、最大 2,449 ドル。返済額の中央値 115 ドル。0.5 ドル以上の回が 95 回。
- ガス代と比べて：Robinhood チェーン（Arbitrum Orbit）の清算ガスは数セント → 中央値 14.5 ドルなら大きくプラス（売却の滑りを除く）。
- 速さ勝負か：同じ市場の清算 289 回を **62 者**が分け合い、同じ分に 2 者以上が清算した分は 190 分中 15 分（8%）。一騎打ちの速さ勝負ではなく、清算者が少なく分散している。ただしブロック内の位置・失敗した取引は未測定。
- 時期：清算は 9/26〜10/11 に集中し、10/12 以降は 1 日 0〜2 回。急落の日にまとまる型。

## 未確認（次に測る）
- wsNET を USDG に売る流動性（Robinhood の Uniswap V3 にプールがあるか、どの深さか）→ 新しい単位 liq_paper_morpho_hilif が QuoterV2 で検算する。
- 先に気づいてから他者が取るまでの秒数（同じ単位が lag_sec に記録）。

## 結論：取れる候補（まねる）
LIF が大きい（LLTV ≤ 80%）市場に絞った Morpho 清算の paper 単位 `bots/liq_paper_morpho_hilif` を作った。本番化するなら flashloan_revert（失うのはガス代だけ）なので live/limits.yaml（1回 0.50 ドル）に収まる。
