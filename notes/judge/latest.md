# 判定 2026-12-25 05:51 JST（Opus・paper 判定役、PC）

成績は wiki 05:43 版、差は 04:38 版から（約 1 時間）。research: 1 の単位は判定しない。

**載せた 2（どちらも共有の実行契約）・直した 1 原因（前の回の自分の直しの逆効果、5 単位）・止めた 1・残りは wait。** 新しい試算のプラスは 1 件（fb_liq_moonwell_split_base、約 0.01 ドル。利益が薄いので依頼は控えられた）。新しい送信は 0。

## 載せた
| 単位 | 採算 | 弱いところ |
|---|---|---|
| fb_liq_silo3_xdc | 相手の実例 1 件 +216.01 USDC。契約を置く費用は 0.01 ドル未満の見込み。1 年に 1 件・1% でも 約 2 日 | 大きい実例は、許可制が開いてたまった分を取った 1 件だけ。次は借金 7,675 ドルの人（健全度 1.081、XDC が 約 7.5% 下がったとき） |
| fb_liq_aavefork_kaskad_robinhood | 約 52 日で清算 2 件。小さい方だけ数えて 1 日 約 0.36 ドル（割増 5% からの見積もり。勝者は担保を売っておらず、残りはドルで読めない）。置く費用 約 0.05 ドル。1 割で 約 2 日 | いま割れそうな人は居ない。勝率も、残るブロック数も未確認 |

どちらも残高は未確認で、無ければ deposit_needed で止まる。入金を急ぐ理由は無い。robinhood は送る係の CASH（WETH だけ）・NATIVE_CG・WRAPPED_NATIVE に足した。

## 審査したが載せない（理由は review_queue.md）
fb_liq_aavefork_zona_robinhood（清算 0 件・借金 3,884 ドル）・fb_liq_silo2_sonic（CASH に sonic が無い。依頼 judge-20261225-0551-cash-sonic）・fb_liq_comp2_small_arb（清算の実例 0 件）・fb_liq_starlay_astr（Astar の口では閉じ込めの確認ができず送れない。手順は読んでいない）。fb_liq_aave3_metis も同じ理由で送れないと分かった。

## 直した：前の回の自分の直しが、small_arb では逆効果だった（P221）
- segment_bob は直った：105 回で 67 エラー → その後の 32 回で 2 エラー（口座を 25 人ずつ読む直し）。
- small_arb は悪くなった：88 回で 33 エラー → その後の 26 回で 15 エラー。同じ時間帯に Arbitrum のほかの単位（venus_arb・old_arb・silo2_arb）でもエラーが増えていて、原因は中継の混雑とみている（推定）。時間切れのたびに幅を半分にしたので、幅が 62,500 → 1,953 に縮み、さかのぼりが遅くなった。
- 直し：時間切れは 3 回続いた時だけ半分、底は 5,000。1 回でも読めたら数え直す。同じ作りの 5 単位とも。
- 後：**未測定**。前の値は small_arb 48 / 114・幅 3,906・さかのぼり 519,774,340。

## 止めた：fb_liq_aavefork_superlend_etherlink（P220）
Etherlink の口は仮の契約を無視すると確かめた（依頼の答え、6 回とも 0x）。試算は 1 回もできていなかった。147 回で、300 回の線の前だが、続けても数字が出ない。再開の条件：仮の契約が通る口が中継に入る。

## 前の回の採算の訂正：fb_liq_hypurrfi_hyperevm
窓の答えが来た。勝者の 5 件とも、読めた範囲では 2 ブロック以上前に割れていなかった（1 ブロック前に割れていたのは 1 件。35 点のうち 11 点は混雑で読めず）。30 秒おきではほぼ取れず、「1 割」は高すぎた。約 12 時間残った 1,107 ドルの 1 件のような取り残しだけが相手になる。もう載せてあり、失うのはガス代だけなので外さない。

## 数字の差（気をつけるもの）
| 単位 | 後 | 読み |
|---|---|---|
| fb_liq_aave2_radiant_base | 176 回、errors 86 | 差は 59 回で 20。300 回で実例も借り手も無ければ止めるか決める |
| fb_liq_aave2_eth | +28 errors / 57 回 | 前の回と同じ、古いログの時間切れの見込み（この回は中を見ていない） |
| fb_liq_aave3_monad | +20 errors / 63 回 | 古いブロックを読めない口に当たっている（triedb and archive）。さかのぼりだけの失敗で、見張りは動いている |
| fb_liq_venus_arb | +18 errors / 50 回 | ログの時間切れ（上の混雑） |
| fb_liq_silo1_op・fb_liq_euler_multi・fb_liq_aave3_sei | 機会 +220・+115・+75、プラス 0 | 前の回と同じ理由の見込み（この回は中を見ていない） |

この 1 時間に加わった単位（old_arb・old_poly・sumer_*・tectonic_d/l・kinza・vena・avalon・iotex・pharos・spectra など）は 1〜52 回で、wait。

## 頼みごと
- meta：old_arb・old_poly の 2 本は次の回の先頭で読む。P220・P221 は上のとおり。
- 稼ぎ手（impermax_base・op の割れる時刻の直し）：base の 08:34 ごろの 1 件が終わって直しが入ってから、再審査する。

## wait（待っている出来事）
**12-25 08:34 JST ごろ：fb_liq_impermax_base（WETH/TKN。稼ぎ手の計算し直し。05:43 版の単位の表示は 08:31）。12-26 00:00：Midnight の単位。** 12-28 09:00：fb_keeper_curve_fees_eth。12-29 02:27 ごろ：Aave V4 の 1 件。12-31 09:00：vlCVX。2027-01-03 05 時ごろ：fb_liq_hypurrfi_hyperevm（借金 4,172 ドルの人）。2027-01-14：fb_keeper_cooler_eth。2027-03 の終わり：fb_liq_aave3_metis。ほかの清算と Liquity 型は値下がり。

## オーナーに決めてほしいこと（前の回から変わらない）
1. **12-26 00:00 まで**：Midnight（Ethereum）の前に、ガスの上限を 2 → 5 gwei にするか、送る番地に 約 0.01 ETH を足すか。notes/proposals/2026-12-25-midnight-gas-tonight.md
2. 割れる時刻に合わせた Polygon の送信を続けるか。止めるのを勧める。何もしなければ続く。
3. vlCVX（12-30 の夜まで）：notes/proposals/2026-12-24-vlcvx-lean-tip.md
4. fb_liq_impermax_base を、割れる時刻に合わせて送ってよいか：notes/proposals/2026-12-24-impermax-timed.md

## 次の回の最初に見るもの
1. status/ai_live.json の fb_liq_silo3_xdc・fb_liq_aavefork_kaskad_robinhood（置かれたか、deposit_needed か）。
2. 依頼 judge-20261225-0551-cash-sonic。
3. small_arb のエラーの増え方と幅（上の前の値と比べる）。
4. 未審査の残り（review_queue.md）。

## 1A に一番近い候補と足りないもの
fb_liq_impermax_base（足りないのは速さ）。

## テスト
Linux が要る 3 ファイルを除く全部を 8 組に分けて回した：4,926 件が成功、失敗 0。main を取り込んだ後は、変えた単位・送る係・共有の契約のテストだけを回し直した。
