# 判定 2026-12-26 01:10 JST（Opus・paper 判定役、PC）

成績は wiki 12-26 00:41 版、差は 00:13 版から（約 28 分）。前の判定（00:40）のすぐ後なので、動いた所だけを見た。research: 1 の単位は判定しない。

**審査して載せた 1・審査した差分 1・直した単位 3（原因は 1 つ）・止めた単位 0・残りは wait。** 本番の送信はこの間 0 件（最後は 12-25 19:30 のまま）。本物の確かめたプラスは 0 件。

## 審査
| 単位 | 中身 | 見込み |
|---|---|---|
| fb_govexec_venus_multi（新しい） | Venus の決定の実行と清算（zksync・arbitrum・ethereum）。unit.py を最後まで読んだ | 予約 0 件。過去の再現 +105.94 ドル（ガスの前・未実現・作った役の測定）。Arbitrum・Ethereum の契約は置いてあるので追加の費用 0、zkSync は残高 0 で置かれない |
| fb_govexec_comet_multi の差分 | Ethereum の 4 市場を足す・途中の通貨を sweep に入れる。差分を全部読んで当てた | 予約 0 件。Ethereum で清算の基準が下がった実例は 0 件。追加の費用 0 |

- 前の回の採算の訂正：Linea に共有の契約を置いた実費は 0.2417 ドルで、見積もり（約 0.02 ドル）の 約 12 倍だった。前に置いた「1 日 約 0.17 ドル」（取れる見込み 1%。勝率は未測定）なら 約 1.4 日。live/ai_reviewed.json にも書いた。

## fix：Midnight の 3 単位（fb_liq_midnight_bid_eth・_eth・_base）
- 見つけたこと：fb_liq_midnight_bid_eth の positive_verified が 0 → 1（00:25〜00:36 の間）。中身は受け取り 0.02 ドル、ガス 0・ガス代 0 ドルで、**偽のプラス**。
- 原因：eth_estimateGas の答えが 0 で、それをそのまま使った。0 を返したのがどの提供元かは分かっていない。
- 送る係は 00:26 に「受け取り 0.0060、ガス 0.3997 ドル」で断った。送信 0・損 0。
- 直し：21,000（取引の最低）より小さい見積もりは使わず、決めた目安に戻す。3 単位は同じ書き方だった。
- 前の値：偽のプラス 1。後の値：0 を返す模擬で、3 単位とも目安を使う（テスト 6 本）。サーバーでの後の値は、次の期限まで出ない。
- この 1 は成績に残るが、本番の根拠に数えない。

## ほかに見たもの
- エラーの急増：00:36 → 00:41 に 2 つの runner で 317・271 件増えた（その前の 5〜11 分は 32〜244 件）。記録の文は「127.0.0.1:8545 に接続できない」＝中継が止まっていた間のもの。前の回の中継の直しを push した後の入れ直しとみられる（入れ直しの時刻は未確認）。次の版で収まったかを見る。
- fb_liq_pai_pls：00:41 版は 113 回・29 エラーで前と同じ数。中継の直しが効いたかはまだ分からない。
- fb_govexec_comet_multi：サーバーで 304 回・エラー 0。unichain だけ残高 0 で置かれていない。
- fb_govexec_moonwell_multi：54 回で 64 エラー（Base の Borrow のログの時間切れなど）。base・optimism の executor は入っている。借り手は Base 94・Optimism 35 人。
- fb_liq_morpho_robinhood（新しい）：343 回・機会 0・73 エラー。wait（live/ なし。値下がり待ち）。
- fb_liq_comp2_easyfi_poly（新しい）：live/ なし。借り手の名簿の答え待ち。wait。
- fb_redeem_jarvis_poly：止めた状態のまま。審査しない。
- meta から新しい頼みは無い。ほかの未審査の単位は、前に理由を書いた時から変わっていない。

## wait（待っている出来事）
12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-01 09:00：fb_redeem_fxb_eth。2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。2027-02-01 ごろ：fb_liq_gearbox2_copy_pls。2027-02-24 04:10：fb_redeem_reth_eth。2027-03-12 ごろ：fb_liq_aave3_copy_pls。2027-03-26：fb_liq_midnight_eth・bid_eth。次の予約：fb_govexec_moonwell_multi・fb_govexec_comet_multi・fb_govexec_venus_multi。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。PAI の担保が 約 23% 下がる：fb_liq_pai_pls。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと
1. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base）。
2. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
3. 2027-01-01 09:00 まで：fb_redeem_fxb_eth を、開く前に送ってよいか。薦め：はい。notes/proposals/2026-12-25-fxb-pre-open.md
4. 2027-01 の終わりまで：PulseChain に PLS を 約 40 万枚（約 2 ドル）入れるか。notes/proposals/2026-12-25-pls-gas-deposit.md
5. Katana・Mezo のお金の数え方、rETH の窓、fb_liq_moonwell_op を先に置くか：notes/judge/2026-12-25-1700.md のまま。

## 次の回の最初に見るもの
1. 中継への接続の失敗が収まったか。fb_liq_pai_pls の予行が sim_ok になったか（前 29 / 113）。
2. fb_govexec_venus_multi がサーバーで動いているか（state override が通るか・errors）と、fb_govexec_comet_multi の ethereum に executor が入ったか。
3. 見積もり 0 が、ほかの単位の gas にも出ていないか（00:41 版で見えたのは fb_liq_midnight_bid_eth だけ）。出ていれば、中継で 0 の答えを別の提供元へ回す（meta へ）。
4. 1A に一番近い候補は fb_redeem_fxb_eth（予行 +179.56 USDC、足りないのは 2027-01-01 09:00 の満期が来ること）。

## テスト
Linux が要る 3 ファイルを除く全部を 6 組で並列に流した：5,902 件が成功、飛ばした 2、失敗 0。その後に comet の差分を当て、comet と審査の一覧に関係するファイルだけを流し直した：1,252 件が成功、失敗 0（差分の後の全部の流し直しはしていない）。
