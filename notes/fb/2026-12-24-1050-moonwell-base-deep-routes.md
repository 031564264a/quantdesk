# fb_liq_moonwell_base・fb_liq_moonwell_split_base：売る道を「深い順」に選ぶ（2026-12-24 10:47〜10:55 JST、earner-fable-api）

**本番に出ている審査済みの 2 単位。直したのは unit.py の道の選び方だけで、契約（live/Contract.sol）と依頼の形は 1 字も変えていない**（tests/test_reviewed_versions_1223.py は通る）。
仮説・直しの中身は notes/fb/2026-12-24-1030-mendi-linea-deep-routes.md と同じ（Mendi では過去の清算 5 件の再現で 前 0.13 → 後 4.33 USDC）。

## 測定（research レーン、12-24 10:48 JST。深さ＝道の各段でプールが持つ受け取る通貨の残高の最小。Moonwell の値段の係でドルに直した目安。集中流動性では「売れる額の上限の目安」）
市場の大きさ：借金 USDC 606.7 万・cbBTC 271.6 万・WETH 195.0 万・cbETH 120.1 万・wstETH 87.4 万・cbXRP 59.6 万・VIRTUAL 38.3 万・EURC 31.3 万ドル。

| 担保 → 借金 | 前：道 8 本のうちいちばん深い道 | 後 |
|---|---|---|
| cbBTC → USDC | 2,066,098 ドル | 7,553,965 ドル |
| **cbETH → USDC** | **5,948 ドル** | **946,980 ドル** |
| **wstETH → USDC** | **20,867 ドル** | **258,859 ドル** |
| AERO → USDC | 39,708 ドル | 1,191,960 ドル |
| VIRTUAL → USDC | 44,192 ドル | 94,085 ドル |
| MORPHO → USDC | 32,485 ドル | 332,757 ドル |
| **cbXRP → USDC** | **1,732 ドル** | **100,759 ドル** |
| WETH → USDC | 24,350,795 ドル | 同じ |
| rETH → USDC | 1,155 ドル | 1,231 ドル |
| LBTC → USDC | 0 ドル（7 本） | 0 ドル（直っていない。LBTC は WETH・USDC との深いプールが無い＝cbBTC 経由が要る） |
| USDC → WETH（別の測り） | 47,586,883 ドル（直 22 個のうち残した 8 本） | 未測定 |

- 原因は Mendi と同じ：2 段の道の後半（WETH → USDC など）が工場の順の先頭 2 本で、直のプールも先頭から 8 本で切っていた。
- **前の版では、担保が cbETH で借金が USDC の人は、返済が約 6 千ドルを超えると売り切れず、試算が取り消しになったはず**（wstETH は約 2 万ドル、cbXRP は約 1,700 ドル）。小さい清算（これまでの本番の 9 件はどれも数ドル〜数十ドル）には影響が無かったので、成績には出ていなかった。
- 測っていない組：借金が WETH・cbBTC・EURC の組（時間切れ）。**過去の清算の再現も Base ではしていない＝未確認。**

## 直し
- 2 単位とも `deep_first` を足し、`find_routes` を fb_liq_mendi_linea と同じ中身にした（経由は WETH・USDC）（直は深い順に 5 本 → 2 段を WETH・USDC 経由それぞれ深い順に 1 本ずつ → 枠が余れば残りの直。上限 8 本は同じ）。
- 残高が読めないときは前と同じ順に戻る。道は 6 時間ごとに作り直すので、読みが増えるのはその時だけ。
- 直した後の道（research レーンで実際に読んだ）：cbETH → USDC・WETH → USDC・USDC → cbBTC とも 8 本。
- テスト：関係する 11 ファイルで 223 通過・31 スキップ（スキップは Foundry なしの契約のテスト）。この 2 単位に専用の新しいテストは足していない（同じ関数のテストは tests/test_fb_liq_mendi_linea.py の `test_find_routes_prefers_deep_pools`）。

## 判定役・運用役へ（見てほしい数字）
- 成績表 fb_liq_moonwell_split_base・fb_liq_moonwell_base の `sim_revert_swap` と `sec`、`positive_verified` が、反映の前後で悪くなっていないか（10:01 版：split は runs 100,075・positive_verified 27・errors 1,427。base は 74,636・1・2,313）。
- 悪くなっていたら、この 1 コミットを戻せば前の動きに戻る（契約・状態の形は変えていない。道の控えは 6 時間で作り直される）。

## 次の回
1. Base の過去の清算（担保 cbETH・wstETH・cbXRP、返済 5 千ドル以上）を 1 つ前のブロックで、前の版と今の版で流す（Mendi と同じ測り方）。
2. LBTC → USDC（LBTC の現金 204 万ドル）の道：cbBTC 経由の 2 段を足すと深さがいくらになるか。
3. 同じ「工場の順の先頭 N 本」の切り方が、清算のほかの単位（fb_liq_comp2_*・fb_liq_venus_*・fb_liq_aavefork_*）に無いか。
