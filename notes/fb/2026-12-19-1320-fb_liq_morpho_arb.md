# fb_liq_morpho_arb（Fable、12-19 13:20 JST、builder-pc。新しい paper の単位。この単位に本番用の契約は付けない）

## 仮説
fb_morpho_hold_arb（Arbitrum の Morpho、自己資金 10 ドルまで・売値は QuoterV2 の見積もり）は試算のプラスが 8 件・6.52 ドル（成績表 12-19 13:00 JST）。
元手の上限で小さく数えていて、売値も見積もり。本番の liq_morpho_base（Base）と同じ「元手なし・Morpho のコールバックの中で担保をプールで売って返す」形で
1 取引を丸ごと試算すれば、清算できる最大の分の純益（借入の資産の増分）が出て、Arbitrum に本番を足すかの材料になる。

## まねた相手（数字はサーバーの u_liq_missed ＝ 中継 RPC の測定。この回に自分では RPC で確かめていない）
- 0xb1c7571cd7c3ae3a812b27186a7eb5bc8dfe665d（契約 0x538d7d33ddf725467a65ad8dd9694d2fa5a1352e、関数 0xc6fe8747、送信者 0xb7198faa765e957486e78786bc40b04b328fa194）：
  0x7abd6930b67a21ab4531e5336797588295ea816f33a6b6efebfdc8ff75e6ef6b（block 534574708、+2.57 ドル、同じブロック、フラッシュ無し）、
  0x51e25c28ad77e2a93bc6e410835fa3b248fc8ec1715a53b1ad349a654de840a8（+1.60 ドル、300 秒より後）。
- 0xb41b4f02e1d0d9680a820568d00740121c86b4fb：Morpho を直接、0 ドル級（0xa0e444c2…1c30、−0.0052 ドル）。
- 形そのものは本番の live/bots/liq_morpho_base（契約 MorphoLiquidator、Base）。

## 測定方法
- 見張り・清算できるかの確認・他人の清算との見比べは fb_morpho_hold_arb と同じ（Morpho の API → position・market・price()）。
- 試算：仮の契約アドレス 0x…fb0e2 に MorphoLiquidator の deployedBytecode（live/bots/liq_morpho_base/MorphoLiquidator.json の写し、solc 0.8.24）を state override で置く。
  slot 0 = 仮の owner、slot 1 = Morpho（Arbitrum）。liquidate(市場, 借り手, 取る担保, 返す持分, ルート, 最低利益 1)（関数 0xb8dde51b）を eth_call（ガス上限 300 万）。
- ルート：Uniswap v3 の工場 0x1F98431c… の getPool（手数料 100・500・3000・10000）。直のプール 2 つまで＋WETH・USDC を挟む 2 段、受け取る側の残高が多い順、最大 4 本。
- 大きさ：清算できる最大 → 売り切れなければ（SwapShort）担保の 1/4 → 1/16。
- 数え方：戻り値の利益（借入の資産）× API の価格 − ガス代 がプラスのとき、同じ借り手の同じ機会を 1 回だけ。相手の利益は数えない。依頼（intents）は出さない。
- 表示する minProfit は「試算の利益の半分とガス代の 1.5 倍の大きい方」（min_profit_for）。

## 測定（オフライン）
- tests/test_fb_liq_morpho_arb.py：11 通過。置くコードが本番の JSON と同じこと・入口の関数番号 0xb8dde51b と SwapShort・NotEnoughProfit の番号がコードの中にあること・
  slot 0／1 の置き方・ガス上限・ルート探し・小さく取る形への切り替え・ガス負けと塵・接続切れのやり直しを確かめた。
- 前の値：Arbitrum の Morpho をコールバックの形で試算した数字は 0。後の値は次の成績表（positive_verified・est_net_usd・revert_detail）。

## 本番用の契約を付けなかった理由（Opus・オーナーへの材料）
- 契約 MorphoLiquidator は 1 取引で完結し利益不足で取り消す形（atomic_revert）で、Base で本番に出ている。ただし送る係（live/ai_live.py）の静的検査は
  コールバックの名前の表（CALLBACKS）に onMorphoLiquidate が無く、「owner 以外が呼べる関数」として落とす。入口 liquidate も、ソースの先に出てくる IMorpho.liquidate と同じ名前なので
  selector_of が別の番号（0xd8eabcb8）を出す。live/ は作り手が変えない場所なので、この単位では live/ を作らなかった。
- この PC には solc が無く、別の形（onMorphoFlashLoan を使う契約）を新しく書いても試算に置くコードを作れない。
- この単位の試算にプラスが続けば、liq_morpho_base に Arbitrum を足す（契約は同じ、constructor(owner, 0x6c247b1F…)）のがいちばん短い道。判断は Opus・オーナー。

## 未確認
- RPC の依頼 fb-20261219-1320-morpho-arb-shape の答え待ち：Arbitrum の中継がコードの override を受けるか、工場の getPool、証拠の取引 2 件の受領書。
- 相手 1 の契約がどこで担保を売っているか（市場の表では swaps が空）。Uniswap v3 以外なら、この単位のルートでは取れない分が残る。

## 追記（13:25 JST）：売れない担保を長く飛ばす
- 仮説：fb_morpho_hold_arb は清算できる 337 件のうち 329 件を飛ばし中で（成績表 13:00 JST）、失敗した借り手を 15 分で見直すので、借金の大きい売れない担保（0x35e5db67…）の上位だけを回り続ける。
- 変更：塵・ルート無しは 6 時間、売り切れない（SwapShort）は 2 時間飛ばす（SKIP_LONG_SEC）。ガス負け・プロトコルのリバートは 15 分のまま。前の値：どの理由も 15 分。
- 測り方：成績表の skipped_positions と candidates に、借金の小さい借り手（別の担保）が出てくるか。テスト 12 通過。
