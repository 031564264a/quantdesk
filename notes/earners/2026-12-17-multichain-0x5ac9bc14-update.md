# 0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd の追記（Morpho 多チェーン、11-08〜11-12）（2026-12-17 14:05 JST、Opus 調査）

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
