# 利益ゼロの原因の洗い出し 2026-12-18 18:00 JST（会話の Opus、オーナー指示「利益が出てない原因を洗い出して改善して」）

## 測定（wiki status、17:45 版）
清算の市場全体（u_liq_missed の 24 時間、44 市場・45 チェーン、他人が取った清算 486 件）：
| 指標 | 値 |
|---|---|
| 全員の純益の合計 | 745.5 ドル |
| うち aave_mantle（3 件、0s+＝同じか次のブロック） | 401.3 ドル（1 件で 400.7） |
| うち aave_ethereum（5 件、same_block 4） | 243.1 ドル |
| うち spark_ethereum・robinhood の Morpho | 53.3・23.2 ドル |
| 遅くても取れた額（slow_catchable、60 秒以上あと） | **11.6 ドル**（ほぼ Base の Moonwell 10.9） |
| 速さを確かめられた 72 件の内訳 | 300 秒より後 30・同じブロック 28・0 秒台 8・ほか |

## 原因（大きい順）
1. **遅くても取れる清算は全市場で 1 日 約 12 ドルしか無い。** 見回り型（30 秒ごと）で狙える上限がこれ。稼ぎの 86%（644/745 ドル）は Mantle と Ethereum の「同じブロック〜数秒」で、こちらは一度も清算できる状態を見ていない（fb_liq_aave_mantle：機会 0・lost_race 2）。
2. **その 2 チェーンは本番に出せない設定。** limits.yaml の max_gas_gwei は ethereum 0、mantle は無し（オーナーだけが変えられる）。
3. **本番 liq_flash_l2 の候補は残りもの。** Arbitrum・Polygon の候補 6,500 件は不良債権・売り先の無い担保で、試算の成功 0。
4. **Moonwell（Base）は送る係が古い依頼を試し続けていた。** runner が「出さなかった回」も古い依頼を latest に残し、ai_live が 5 秒ごとに同じ清算を試して LiquidateFailed(3)。本物の機会は現金不足の合間に他者が先に取る（lost_race 39・won 0）。
5. **paper の大きなプラス（ds_ の数千〜1 万ドル）は見積もりだけ。** 同じ取引の試算で確かめた分は約 10 ドル。

## 直したこと（この回）
| もの | 前 | 後 |
|---|---|---|
| start_relay.sh の鍵付きテンプレート | `${URL/arb-mainnet/{net}}` が bash で壊れ、Alchemy・dRPC は 1 本も足せず（keyed_probe 6/19、Ankr と Infura だけ） | 置き換える文字を変数に。start_relay.sh の変更でも中継を再起動 |
| runner の依頼（intents） | 出さない回も古い依頼が残る | 出した回だけ残す |

## 次の一手（オーナーの判断が要るもの）
- Mantle・Ethereum を本番に出すか（limits.yaml の max_gas_gwei）。出すなら、毎ブロック見る速い単位（fast_aave_small の形）で Mantle の Aave・Lendle を見る必要がある。30 秒ごとの単位では取れない。
- 測り方：u_liq_missed の aave_mantle の清算に対して、こちらの単位が「清算できる状態を先に見たか」（won_race / lost_race）。

## 追記 18:20（オーナー「作る」）：Mantle を毎ブロック見る
新しい単位は作らず、既にある毎ブロックの paper bot（bots/fast_aave_small、Mantle は 1 秒ごと）を直した。まねる相手は aave_mantle の清算者 0xbfd8bc7c…（ブロック 104711709、純益 400.68 ドル）。
| 指標（mantle） | 前（17:45） | 目標 |
|---|---|---|
| borrowers | 14 | 数百以上 |
| watching | 0 | 1 以上 |
| 清算との比較 | missed 8・won 0・tie 0・lost 0 | missed が増えず、won/tie/lost が付く |
直した点：借り手を Borrow・Repay・LiquidationCall から集める／遡りの失敗で諦めない／借り手をファイルに残す／借入 5,000 ドル超も見張る（全 14 チェーン共通）。
残る心配：Mantle のログを読める提供元が中継に少ない（「API key が要る」の断り）。requests/rpc/pc-20261218-1820-mantle-aave-logs.json で読めるかを確かめる。
