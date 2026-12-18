# 稼いでいる主体：0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd（多数の小さいチェーンの清算）

出典：Dune 公開クエリ 9244832（Aave v3、2026-09-04〜12-03）・9244841（Morpho Blue、同）・4216704（Morpho 清算一覧、〜11-12）の保存済み結果（読み取りのみ）。

## 手口
- 同じアドレスが **Optimism の Aave v3 の tx.to 1 位（ボーナスの 21%）**、Mantle の Aave v3（65%）、Morpho の Monad（39%）・Sonic・XLayer・Tezos EVM の tx.to 1 位、Morpho World Chain（481 回、中央値 0.03 ドル）、Unichain にも出る。
- つまり「1 つの清算プログラムを小さいチェーンへ次々に移植している」主体。objective の「別チェーンへの移植」をすでにやっている。
- 1回いくら：小さいチェーンでは 1 回 0.03〜数ドル。Optimism Aave は 90 日で約 1.4 万ドル（6.98 万ドル × 21%）。
- 速さ勝負か：小さいチェーンでは競争相手が 1〜5 者で、この主体が先回りして全部を見ている。新しいチェーンほど最初に入った者が取る形。

## 結論：取れない（単独では）／示唆あり
小さいチェーンを「誰も見ていない」と考えるのは誤り。ここはすでに汎用の清算 bot が入っている。差をつけるなら、この主体が扱っていない市場（LIF の大きい新しい市場、Robinhood の株式トークン担保など）に絞る。新しい単位は作らない。

## 履歴：2026-12-17-multichain-0x5ac9bc14-update.md からまとめた（2026-12-18 整理役。同じ相手のノートが 2 つあったため。中身はそのまま）

元の見出し：0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd の追記（Morpho 多チェーン、11-08〜11-12）（2026-12-17 14:05 JST、Opus 調査）

- 手口：清算（Morpho Blue Liquidate）
- チェーン：base・worldchain・robinhood・arbitrum・arc・monad
- 市場：base cbBTC/USDC(86%)、worldchain WLD/USDC(77%)・WBTC/USDC、arc cirBTC/USDC、monad WMON/AUSD
- 稼ぎ手：0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd（既存ノート notes/earners/multichain-0x5ac9bc14.md）
- 中身：Morpho.liquidate を小口で多数。
- 証拠の取引：
  - 0x14f0a69852514e1ec68ec8af74cd06b94fdc3ff2ec668789d22738ab10b0505c（base cbBTC/USDC、返済 49.93、総額 +2.23（読んだ））
  - 0x33cd64056b50041663f74f8591ed5a1be484d37b8ec781ffc78fab060613de52（worldchain WBTC/USDC、返済 0.64、総額 +0.03（読んだ））
  - 0xbd3899c1e18bf5cdb7a0dc55b5520b2c0fc758c367607874a9a3f0ae80cb40d5（arc cirBTC/USDC、総額 +113.93（読んだ））
- 利益：（読んだ・ガス抜き）4 日で 139 件。worldchain 66 件で総額 +82.41。worldchain 全体 380 件のうち 286 件は 0x5fd52383db85758d9bec63f5a40c7f0bcbc9dc80 の総額 0.14 ドル（塵）。
- 速さ：未測定。
- 換金ルート：未読。
- 元手：未読。
- quantdesk のカバー：既存ノートの結論（単独では取れない）のまま。worldchain・arc・monad の Morpho は u_liq_missed の表に出ていない。
- まね方：新しい単位は作らない。「この主体が取らずに残した市場」を探す材料として使う。
- 出典：読んだ元：Dune の Morpho チームの公開クエリ 4216704（Morpho Liquidation Events）の保存済み結果（実行 2026-11-12 15:57 UTC、11-08〜11-12 の 3,000 件）。利益＝押収額 − 返済額（Morpho API の価格、**ガス代・スワップの損を引いていない総額**）。自分では測っていない＝他人の数字。
