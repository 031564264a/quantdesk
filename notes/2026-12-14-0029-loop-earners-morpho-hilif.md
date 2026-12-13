# 改善ループ 2026-12-14 00:29 JST：稼いでいる主体の洗い出し（Morpho 清算）→ liq_paper_morpho_hilif、Ink・Celo・Soneium のログ取得を修正

## 0. 稼いでいる主体（notes/earners/）
仮説：清算者が少なく分散した市場に、平常時にも繰り返し稼いでいる主体がいる。
測定（Dune 公開クエリ 4216704 の保存済み結果 2026-09-12〜11-12、9244832・9244841 は 9/4〜12/3。読み取りのみ。オーナーの Dune は実行不可）：
| 主体 | チェーン・手口 | 回数・額 | 速さ勝負か | 結論 |
|---|---|---|---|---|
| 0x3586aa1d | Robinhood・Morpho wsNET/USDG（LIF 12.7%） | 106 回/13 日、計 2.37 万ドル、中央値 14.5 ドル | 同市場 62 者で分散、同じ分に 2 者以上は 8% | **取れる候補 → まねる** |
| 0x35210940 ほか | World Chain・Morpho WLD/USDC | 201 回/41 日、計 2,633 ドル、中央値 0.22 ドル。回数1位 0x5fd52383 は 1,875 回で計 27 ドル | 上位 3 者で 87% | 取れない（規模が小さい） |
| 0x5ac9bc14 | Optimism・Mantle の Aave v3、Morpho の Monad・Sonic・World Chain・Unichain など | 小さいチェーンを横断して tx.to 1 位 | 先に入った者が取る形 | 取れない（単独では）。「小さいチェーン＝無人」ではない |
| 0xf73b940e ほか | Celo・Uniswap V3 の循環裁定 | 16 件で計 0.09 ドル | — | 取れない |
| （参考）HyperEVM | Morpho、3 者で 93%（14 回で 25 万ドル、1 回 29〜60 万ドルの返済） | 急落時の大口だけ | 資金・速さが要る | 取れない |
結論：まねる対象は「LIF の大きい市場（LLTV ≤ 80%）× 清算者が分散したチェーン（Robinhood）」。ただし wsNET の清算は 9/26〜10/11 に集中し、以後は 1 日 0〜2 回。

## B. 作った単位：bots/liq_paper_morpho_hilif（runner、INTERVAL_SEC 300）
- Morpho API で Robinhood・Flare・HyperEVM の HF ≤ 1.03 を読み、LLTV ≤ 0.80 の市場だけ。起動時の HF<1 は基準として分ける。
- Robinhood では受け取る担保を Uniswap V3 QuoterV2（4 手数料帯）で借入トークンに売った額を見積もり、verified_net を出す。プールが無ければ no_liquidity（式のボーナスは取れない）。Flare・HyperEVM は model_only。
- Morpho API の清算取引（MarketLiquidation）から、清算者ごとの回数と、自分が見つけてから他者が取るまでの lag_sec を記録。
- 未確認：Morpho API の transactions のフィールド名（`MarketLiquidationTransactionData`）をこのセッションから実際の応答で確かめられていない。違えば last_error に「liquidations: …」が出る → 次の回で直す。
- 別プロセスは増やしていない。

## A. 直したこと
1. arb_paper_ink・arb_paper_celo・arb_paper_soneium（DeepSeek：fix）
   - 原因（数字）：Ink 26 回中 21 回、Celo 26 回中 6 回のエラーが allnodes/publicnode の `-32701 Please specify an address`（address 無しの eth_getLogs を拒否）。プールが 10 個を超えると address を付けない作りだった（publicnode の 10 個制限を避けるため）。
   - 修正：`get_logs()` を追加。address 無しを拒まれたら 10 個ずつに分けて取り直す。範囲の制限（「ranges over … blocks」）には範囲を半分に割って取り直す（最小 100 ブロック）。テスト追加（tests/test_units_2026_12_13b.py）。
   - 前後の比較：次の判定で arb_paper_ink の errors/runs（修正前 21/26）と swap_logs（修正前 0）を見る。
2. 2 件目は見送り：keeper_paper_convex/aura は直近のエラーが中継の再起動（13:30Z）による接続断で、コードの不具合ではない。どちらも Ethereum 本体（live/limits.yaml の対象外）なので優先度を下げた。

## DeepSeek の判定との違い
- arb_paper_soneium（fix）：verified 0・max_best 0.008 ドルは「推定が過大」ではなく「機会がガス代に届かない」。ログ取得の修正はしたが、機会そのものは取れないと見る。
- liq_paper_morpho（wait）：同意。ただし平常時は wsNET のような高 LIF 市場でも 1 日 0〜2 回なので、待つ対象を hilif 単位の verified_pos に置き換える。

## サーバーの状態（wiki ブランチ）
- 最新の status は 13:45Z（この回の開始 15:2x UTC の約 1 時間 40 分前）。15 分ごとの取り込みが止まっている可能性。DeepSeek の判定は 13:30Z（約 2 時間前）。
- 13:30Z に qd-relay・qd-runner を再起動。その直後に liq_paper_aave の ethereum/base/optimism、keeper_paper_aura で「127.0.0.1:8545 に接続できない」。
- このセッション（クラウド）からは中継に届かないため、オンチェーンの値（wsNET のプールの有無など）は確かめていない。
