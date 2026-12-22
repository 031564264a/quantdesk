# 判定 2026-12-23 06:00 JST（Opus・paper 判定役、PC）

前回は 12-23 05:00。数字は wiki 05:33 版（前の値は 04:45 版、48 分前）。research: 1 の 132 単位は判定しない。

**promote 2・demote 0・fix 3（中継・Polygon の塵・Benqi の記録）・ほかは wait。** 本番の点検は ok（problems 0、05:33）。

## promote：fb_liq_hyperlend_alg_hyperevm（HyperEVM、HyperLend の清算）
- 契約を最後まで読み、sha256 付きで live/ai_reviewed.json に載せた（記録は live/requests/2026-12-23-hyperlend-alg.md）。確認済みの契約との差は algebraSwapCallback の 1 つだけ。
- サーバーの paper のプラスは 0 回（35 回動いて、割れた借り手 0 人）。根拠は 12-19 22:50・12-22 19:50 のオーナー指示。
- 見込みは小さい：作った役の見積もりで手取り +0.3%。動かし直していない。
- 次の回：デプロイを確かめたら、fb_liq_hyperlend_hyperevm を止め、同じコミットで ONLY_BETTER を False にする。

## promote：fb_peg_frxusd_eth（Ethereum、frxUSD の発行・償還と市場の差）
- positive_verified 3 → 7。送る係の見積もり（ガス約 2.4 倍）でも黒字の回が初めて出た（sendable 0 → 2、いちばん良い値は −0.23 → +0.21 ドル）。
- 契約は 05:56 に会話の Claude がオーナー指示で付けた。別の役として最後まで読み、sha256 付きで審査済みに載せた（live/requests/2026-12-23-peg-frxusd-eth.md に追記）。
- 同じ変更で送る係が「払う上限を利益に収まるまで下げて送る」ようになった。閉じ込めの守りは抜けないことをコードで確かめた。
- 見込みは小さい：先に出せていたのは won 5・lost 49。受領書の損益の合計がマイナスになったら止める（P154）。

## fix
### 1. 中継：4 つの断り（P153）
- 仮説：文面が中継の表に無く、別の提供元に聞けば読めるログの断りを単位に返している。
- 測定：48 分で fb_liq_moola_celo の errors 37 → 41（48 回中 4）、fb_redeem_lai_bsc 26 → 31（48 回中 5）。
- 直し：eth_getLogs のときだけ別の提供元へ回す。結果は次の回に見る。

### 2. fb_liq_aave2_poly_3f4a：担保が塵の不良債権を機会に数えていた
- 測定：前回足した記録（misses）で中身が分かった。機会は 11 → 17。版に出ている分は、借入 0.57〜0.93 ドル・担保 0.02 ドル未満で、試算は赤字（約 −0.018 ドル）か取り消し。
- 直し：担保が 0.5 ドル未満なら試算しない（fb_liq_aave2_eth と同じ）。取れる機会は減らない。

### 3. fb_liq_benqi_avax
- さかのぼりの幅の自動調整（前回の直し）は動いた（幅 707〜1,562 で上下）。errors の割合は 39%（46 / 117）→ 26%（25 / 96）。
- ただし進みは速くなっていない：48 分で 8.6 万ブロック（前は 65 分で 13.2 万）。残り 約 657 万。残る失敗は 4 秒の時間切れ。
- 機会 17 → 20 は全部取り消し（sim_revert_protocol）で、理由が残っていない。直近 8 件を misses に残すようにした。

## 前回の直しの確認
- P151（Unknown state）：効いた。04:56〜05:32 版の 36 分・800 回で fb_liq_aave2_avax の errors 768 のまま、aave3_avax 164 のまま。閉じる。
- fb_auction_folio_base：1,230 回増え、fast: 1 の印が付いた（契約がある単位だけに付くので、デプロイ済みとみる。番地は未確認）。errors 0。
- fb_liq_aave_mantle は 04:53 ごろ止まった。agni は 2,349 回・errors 38（+2）。

| 次に比べる値 | 04:45 版 | 05:33 版 |
|---|---|---|
| fb_liq_moola_celo の errors | 37 | 41 |
| fb_redeem_lai_bsc の errors | 26 | 31 |
| fb_liq_aave2_poly_3f4a の opportunities | 11 | 17 |
| fb_liq_benqi_avax の errors / 回 | 178 / 463 | 203 / 559 |
| fb_peg_frxusd_eth の sendable | 0 | 2 |

## 本番の送信
前回から 0 件（最後は 04:26 JST の fb_liq_moonwell_split_base）。

## deposit_needed（入金はオーナーだけ）
fb_liq_aave3_linea・morpho_bera・morpho_flr・morpho_kaia：残高 0 ドル。fb_liq_aave2v3_avax・benqi_avax：残高 0.13 ドル。

## wait（待っている出来事）
- 清算の単位（fb_liq_*）：HF<1 で小口でない借り手。fb_liq_morpho_eth（回数を理由に止めない。機会 +119 は全部、売れない担保）・aave2_eth・euler_base_c64f・moonwell_op・tectonic_cro・sumer_base を含む。
- fb_liq_midnight_eth：12-24 の回で決める（期限 12-26 00:00 JST）。
- fb_keeper_rain_poly：今日 09:00 JST。予行は sim_ok（9.90 ドル相当）。fb_keeper_vlcvx_kick_eth：12-24 09:00 JST。fb_keeper_curve_fees_eth：月曜の回収。
- fb_keeper_ripcord（新しい）：倍率が線を超えること。いちばん近いのは Ethereum の ETH3x で、あと 6.6% の値下がり。live/ は無い。
- fb_redeem_*：安い売り物。fb_redeem_base_6b29 は機会が初めて 1 回出たが、ガスの後は赤字。
- fb_keeper_sovryn_rsk：protocol が止まっている間は機会 0。
- fb_auction_folio_bsc：作った役が自分で止めた（勝者の手取りが 10 件で約 0.3 ドル）。
- fb_morpho_hold_arb・base（8・9 のまま）：担保を持ち続ける手口なので出さない。ds_bridged_lag_measure・cx_*（runs 300 未満）：変化なし。

## 1A に一番近い候補と足りないもの
fb_keeper_rain_poly：足りないのは、最初のブロックの先頭 5 番目までに入れるかの実測。今日 09:00 JST の後に見る。
