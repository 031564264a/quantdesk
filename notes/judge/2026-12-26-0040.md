# 判定 2026-12-26 00:40 JST（Opus・paper 判定役、PC）

成績は wiki 12-26 00:22 版、差は 12-25 23:33 版から（約 49 分。その前の 22:31 → 23:33 も見た）。プラス・依頼・エラーが半分以上・新しい単位を機械で選んで読んだ。research: 1 の単位は判定しない。

**審査して載せた 3・止めた単位 0・unit.py を直した単位 0・中継を直した 1・残りは wait。** 本番の送信はこの間 0 件（最後は 12-25 19:30 のまま）。確かめたプラスが新しく出たのは fb_liq_moonwell_base の 1 回（+0.061 ドル、送信なし。確かめ直した時には消えていた）。

## Midnight（00:00）：送信 0・損 0
| 単位 | 機会の合計 | プラス | 理由 |
|---|---|---|---|
| fb_liq_midnight_base | 0 → 162 | 0 | sim_negative 162（ガス代に負け） |
| fb_liq_midnight_eth | 0 → 137 | 0 | sim_negative 137、他人に取られた 6 |
| fb_liq_midnight_bid_eth | 0 → 148 | 0 | sim_negative 148、他人に取られた 3 |

- 相手は Base で期限の 約 0.8 秒後、Ethereum で 約 216 秒後に始めた。勝者の残りは、稼ぎ手が読んだ分で 1 件 0.04〜4.42 ドル（notes/fb/2026-12-26-0007-midnight-result.md）。
- **見込み（時刻だけ進めた試算の +29〜90 USDC）は外れ。** 「だれも先に取らない」と置いていた。入金しなかったことの損は、多くて 約 0.45 ドル（Ethereum）。
- 3 単位は止めない（Ethereum の見張りは期限の 約 2 時間後まで続き、その後は軽くなる作り）。次に大きい期限は 2027-03-26（117 万 USDC の市場）。その前の小さい期限（最初は 2027-01-08 ごろ、97 ドル）は当てにしない。

## 審査して載せた 3（どれも共有の実行契約。中身・sha256・採算は live/ai_reviewed.json）
| 単位 | 待っている出来事 | 見込み |
|---|---|---|
| fb_redeem_fxb_eth | 2027-01-01 09:00 の満期 | サーバーの予行 +179.58 USDC（未実現・勝率は未測定） |
| fb_govexec_moonwell_multi | Moonwell の次の予約 | ほぼ 0（実行した人が同じ取引で清算も取る） |
| fb_govexec_comet_multi（新しい） | Compound v3 の市場の畳みの予約 | 2 か月に 2 回、2 番手の実績 約 498 ドル（勝率は未測定） |

- moonwell_multi は前の審査の後に版が変わったので、差を全部読んだ。手順の変更は、決定の実行を「失敗しても続ける」形にした 1 か所。
- 00:39 の版で確かめた：3 単位とも関門を通り、本番の列（速い runner）で動いている。fb_redeem_fxb_eth の executor は 0x58fe1efb…（Ethereum の共有の契約）。comet の unichain は残高 0 で置かれていない（deposit_needed。予約が無いので今は要らない）。

## fix：中継（quantdesk/agentdesk/rpc_relay.py）
- 仮説：fb_liq_pai_pls の予行の rpc_denied は、単位でなく提供元の違い。
- 測定（judge-20261225-2300-pai-rehearsal）：同じ値の仮置きが 3 回のうち 2 回「invalid argument 2: hex number with leading zero digits」で断られ、1 回は通った。コードの仮置きだけなら通る。もう 1 つ、「eth_getLogs reaches back at most 100000 blocks」も一部の提供元だけの断りで、この単位のエラー 19 回（77 回中）の最後の文がこれだった。
- 直し：この 2 つの断りだけ、別の提供元へ回す。引数の誤りや契約の取り消しは今までどおり返す。Midnight が終わってから push した（push で中継が再起動するため）。
- 前の値：予行の sim_ok 0 回、エラー 19 回 / 77 回。00:39 の版ではまだ 29 / 113 回で予行も rpc_denied（予行は 00:31 のもの。中継が新しくなる前か後かは未確認）。効いたかは次の回に見る。

## ほかに見たもの
- fb_mint_qing_pls：まだ載せない。2 者より前からの普段の利用は受領書で示された。作った側の説明と、差が開き直す回数がまだ無い。理由は notes/judge/review_queue.md。
- fb_liq_aave2_radiant_base：22:31 → 23:33 のエラーは 299 回中 167 回だった。その後の 49 分は半分未満。さかのぼりは進んでいる（41,185,843 → 41,035,843）。
- fb_liq_moonwell_split_base：確かめたプラス 51 のまま、他人に取られた回が 55 → 56（23:33）。送信 0。続ける。
- fb_govexec_moonwell_multi：サーバーで 42 回動いて 49 エラー（Base の Borrow のログの時間切れと、中継の空き無し）。借り手は Base 94・Optimism 23 人、Base の予約の読みは残り 367,570 ブロック（23:33）。
- fb_liq_aave3_multi：準備できた市場 55 → 61（23:33）。エラーは 25 回中 84。
- エラーが半分以上の単位（fb_liq_venus_arb・fb_liq_comp2_main_eth・fb_liq_aave3_main_eth・fb_auction_teller_multi など）は、記録に出ている文が中継の空き無し・時間切れ・接続の失敗。止めない。Ethereum・Arbitrum・Avalanche の混雑は続いている（relay_doctor 00:24）。
- fb_redeem_jarvis_poly（新しい）：作り手が止めた状態で入れている。審査しない。
- 共有の実行契約は審査の版（f2aa0d8f…）のまま。ほかの未審査の単位は、前に理由を書いた時から unit.py・契約が変わっていない。

## wait（待っている出来事）
12-28 の未明：fb_liq_impermax_base。12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-29 19:30 ごろ：fb_liq_silo2_arb。12-31 09:00：vlCVX。2027-01-01 09:00：fb_redeem_fxb_eth。2027-01-02〜03：fb_liq_hypurrfi_hyperevm。2027-01-14：fb_keeper_cooler_eth。2027-02-01 ごろ：fb_liq_gearbox2_copy_pls。2027-02-24 04:10：fb_redeem_reth_eth。2027-03-12 ごろ：fb_liq_aave3_copy_pls。2027-03-26：fb_liq_midnight_eth・bid_eth。次の予約：fb_govexec_moonwell_multi・fb_govexec_comet_multi。cDAI がまとまって売られる：fb_liq_comp2_ctoken_pls。PAI の担保が 約 23% 下がる：fb_liq_pai_pls。BTC が 約 47,180 ドルを割る：fb_keeper_musd_mezo。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと
1. **12-28 06:53 ごろまで**：Base に 約 0.003 ETH を足すか（fb_liq_impermax_base）。
2. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
3. 2027-01-01 09:00 まで：fb_redeem_fxb_eth を、開く前に送ってよいか。薦め：はい。notes/proposals/2026-12-25-fxb-pre-open.md
4. 2027-01 の終わりまで：PulseChain に PLS を 約 40 万枚（約 2 ドル）入れるか。notes/proposals/2026-12-25-pls-gas-deposit.md
5. Katana・Mezo のお金の数え方、rETH の窓、fb_liq_moonwell_op を先に置くか：notes/judge/2026-12-25-1700.md のまま。

Midnight のガス代の入金は、期限が過ぎたので取り下げ。

## 次の回の最初に見るもの
1. fb_govexec_comet_multi・moonwell_multi のチェーンごとの executor に番地が入ったか。
2. fb_liq_pai_pls の予行が sim_ok になったか、エラーが減ったか（前 19 / 77）。中継の再起動の後に、ほかのチェーンのエラーが増えていないか。
3. fb_govexec_comet_multi がサーバーで動いているか（count・seen・errors）。
4. 1A に一番近い候補は fb_redeem_fxb_eth（足りないのは満期が来ること）。

## テスト
中継の直しの後、Linux が要る 3 ファイルを除く 446 ファイルを 6 組で並列に回した：5,842 件が成功、飛ばした 2、失敗 0。新しい版を取り込んで 3 単位を載せた後は、中継・3 単位・審査の一覧に関係するファイルだけを流し直し、失敗 0。全部の流し直しはしていない。
