# fb_liq_euler_arb_0a1e（Fable、12-18 08:30 JST、新しい paper の単位＋本番用の契約）

定期の bot 作り。実資金なし・送信なし・鍵なし。live/ai_reviewed.json には載せていない（機械の関門が paper のプラスを確かめてから）。
種類は清算（Euler v2）。Arbitrum・Moonwell 以外。この回の新しい単位はこれ 1 つ。

## なぜこれか（ほかを作らなかった理由も）
- 市場の表（wiki status/markets.json、12-18 07:58 JST の版・54 市場）で、資金のある Base・Arbitrum・Polygon のうち
  「証拠の取引があり、fb_・cx_・ds_・本番のどれも持っていない」行は euler_arbitrum_0x0a1ecc だけだった
  （前の回まで Euler の行は証拠 0 件。この版で初めて、受領書つきの清算が 1 件出た）。
- ほかの候補：comp2_base_0x73902f は Moonwell の市場（fb_liq_moonwell_base が持つ）／aave_arbitrum・aave_polygon の本家は同じブロックの
  速さ勝負（slow_share 0。調査ノートで「まねない」）／euler_polygon×2・euler_base は証拠 0 件／aave_ink・morpho_auto_robinhood は資金の無いチェーン。
- 台帳（status/event_ledger.json、events 20710）の Base・Arbitrum の新顔は無し。フラッシュローンの借り手の輪をまねる型は前々回に外れた
  （fb_arb_cycle_base_8a7c は受領書 559 件で輪 2・相手の手取り −0.0017 ドル、fb_arb_cycle_arb_479b は 299 件で輪 0）ので繰り返さない。
- 前回の fb_redeem_base_6b29 は 40 回動いて shape_verdict「TroveManager の形が読めない：sorted,stable」（前提が外れた見込み）。償還の型も増やさない。

## 仮説
Arbitrum の Euler v2 は清算者が 1 者しかおらず（24 時間で 1 件・1 人）、清算の割引が小さい（相手の 1 件は 0.15%）ので大手が来ない。
相手と同じ「Morpho のフラッシュローン → 清算 → 担保を引き出して Curve か Uniswap v3 で売る → 返す」を 60 秒おきに試算すれば、
たまにガス後プラスが見え、相手より先に見える回がある。

## まねた相手
- 清算人の契約 0x4f6ed9dd81e853593c77ccb4ed116cdd5e381db1（送り主 0xa89dfc3fce37f1dc04cb15f9604c3869ca87b1ac、関数 0xf0d8c91f）。
- 証拠の取引 0x288a2a46585c44e55d028470cba04ddf9606aa9ffc47322d10cd1d111ca831b7（Arbitrum・ブロック 534286390）：
  Morpho（0x6c247b1f6182318877311737bac0844baa518f5e）のフラッシュローン → Euler の借入 vault 0x0a1ecc5fe8c9be3c809844fcbe615b46a869b899 で
  借り手 0x030f29c6027c02ebe3d8b8d6e77bc533ea69d27e を清算（借入 USDC 125.751448・担保 USDT）→ Curve のプール
  0x49b720f1aab26260beaec93a7beb5bf2925b2a8f で USDT 125.940150 → USDC 125.791258 → 返して USDC 0.039810 が残る。ガス後 +0.0058 ドル。
- 数字の出どころ：サーバーの u_liq_missed が受領書から計算した値（wiki status/markets.json）。この作業場からはチェーンも探索ページも読めず、
  私は受領書を読み直していない。notes/earners にこの相手のノートは無い。
- **根拠は 1 件・0.006 ドルで弱い。** 相手の契約の中身（関数 0xf0d8c91f の引数）は見ていない。手順は Euler 公式の清算 bot
  （EVC の batch：enableController → liquidate → repay → disableController、担保 vault の持分を redeem）を写した。

## 測定方法（作り）
1. ログ 1 種類の問い合わせ（アドレスを絞らず、署名 2 つ）：EVC（0x6302ef0f…1066。liq_paper_euler と同じ）の ControllerStatus で借り手と借入 vault、
   vault の Liquidate で他人の清算。Liquidate は「EVC() がこの EVC を返す vault」が出したものだけ信じる。
2. 見る借り手は「清算が 1 回でも起きた vault」のものだけ（最初は相手の vault。ほかの vault は清算が見えたら足す ＝ 稼いでいる相手がいる市場だけ）。
3. accountLiquidity(借り手, true) で 担保の値打ち < 借金の値打ち → EVC.getCollaterals → checkLiquidation(仮の清算者, 借り手, 担保 vault) の maxRepay が最大の担保。
4. 試算：EulerFlashLiquidator（単位の live フォルダの Contract.sol、新規・未デプロイ）を state override で置き、
   flashLiquidate(debtVault, collVault, violator, repay, route, minProfit) を eth_call。repay は maxRepay の全部と半分。
   ルートは 相手の Curve のプール（通貨が合えば先頭）→ Uniswap v3 の 4 つの手数料 → v2 型 → 中継の通貨（WETH・USDC・USDT）経由の 2 段。
5. **利益は借りた通貨そのもので数える**：契約の戻り値 ＝「返した後の残高 − 借りる前の残高」。借りる通貨が USDC・USDT・USDC.e・WETH の vault だけ試算する
   （それ以外は price_unreliable で見送り）。vault の値打ちの数字（オラクル）は「清算できるか」の判定にだけ使い、利益には使わない。
6. 依頼（intents）：ガス後プラスのときだけ。minProfit は「試算の利益の半分」と「ガス代の 1.5 倍」の大きい方（試算の利益は超えない）。
7. 速さ：他人の Liquidate を見たとき、こちらが前のブロックでガス後プラスを見ていれば won_race、借り手は知っていたのにプラスを見ていなければ lost_race、
   借り手を知らなかったら unknown。割り込みはしない（確定したログといまの状態だけを読む）。

## 損をしない形か（12-18 オーナー指示「取れても売れない・払い戻せない・評価額が実は違って損した、が絶対に無いように」）
- 1 取引の中で、借りる（Morpho・手数料なし）→ 清算して借金と担保の持分を引き受ける → 引き受けた借金を全部返す → 担保 vault の持分を全部引き出す →
  プール直で借りた通貨に替える → 返す → 利益が 0 か minProfit 未満なら取り消す。
- 取り消す条件：清算が通らない（健全・取りすぎ・待ち時間中）／借金が残る（disableController が断る）／担保が来ない（NoYield）／
  **担保 vault に現金が無くて引き出せない（持分を持ち続けない）**／換金が返済に足りない（SwapShort）／利益が 0 か minProfit 未満（NotEnoughProfit）。失うのはガス代だけ。
- 終わったあと契約に残るもの：通貨 0・持分 0・借金 0・controller なし・承認 0（テスト test_evm_nothing_is_left_behind が実行して確かめる）。
- 担保も持分も持ち続けない。受け取ったものを持つ型ではないので、本番用の契約と live.yaml（guarantor: flashloan_revert）を付けた。

## 弱いところ
- 上のとおり根拠が 1 件。Arbitrum の Euler は借り手が少なく（liq_paper_euler で 2 口座）、機会は月に数回かもしれない。
- 契約は新規。テストは手元の EVM（py-evm）で、EVC と vault のまね（batch の終わりの口座の検査・controller・現金不足・待ち時間を写したもの）を相手に通しただけ。
  **本物の EVC・vault では未実行**。サーバーの最初の清算できる借り手で candidates の result が sim_ok になるか、revert_detail に何が出るかが最初の確認点。
- Curve のプール（種類 5）は exchange(int128,int128,uint256,uint256) と coins(uint256) を前提にしている（相手のプールの型は未確認。違えば BadRoute か
  プロトコルの断りで取り消し → Uniswap v3 のルートに回る）。
- 相手の割引は 0.15%（125.94 ÷ 125.75）。Uniswap v3 の 0.01% か Curve でないと利益が残らない。ガス代（Arbitrum で 0.02〜0.03 ドル）を引くと、
  借金 100 ドル級ではほぼ 0。プラスになるのは借金が数百ドル以上か、割引が深いとき。
- 60 秒おき。相手が毎ブロック見ていれば遅い（証拠の 1 件は markets.json の区分で no_health_check ＝ 清算できるようになった時刻が分からない）。
- Opus が本番に出す前に見てほしい点：owner だけが呼べる flashLiquidate の引数で vault・プールを渡す（契約に固定していない）。
  何を渡しても、借りた通貨が増えなければ取り消す。EVC のアドレスだけ constructor で固定。

## 前後で比べる指標
- 前の値：Euler を「本番と同じ取引」で試算する単位 0（liq_paper_euler は模型で shots 3・verified_pos 0）。fb_ 27 個の positive_verified の合計 18（うち 17 は morpho_hold の 2 つ）。
- 後で測る：shape_verdict、accounts・watched_accounts・active_vaults、candidates の result、positive_verified、race_cum、earner_seen、
  fail_by_kind、revert_detail、evidence_pools_found。

## テスト
tests/test_fb_liq_euler_arb_0a1e.py：20 本（ネットワークなし 10 本＋手元の EVM で埋め込みのバイトコードを動かす 9 本＋solc があるときだけの一致 1 本）。
この作業場では 19 本が通り、solc の 1 本は飛ばした（native の solc が無い。バイトコードは npm の solc 0.8.24・optimizer 200 で作った）。
テストで見つけて直したこと：契約の入口を liquidate と名付けると、送る係（live/ai_live.py の selector_of）がソースの先頭にある
vault の interface の liquidate(address,address,uint256,uint256) からセレクタを作ってしまい、依頼が契約に届かない → 入口を flashLiquidate に変えた
（テストが selector_of と単位の calldata の一致を確かめる）。

## 結論
まだ無い（サーバーで動いてから）。止める条件：shape_verdict が「vault が読めない」のまま／candidates がプロトコルの断りばかりで sim_ok が 1 回も無い
（手順が本物と違う → 直すか止める）／7 日で unhealthy_accounts がずっと 0 かつ third_party_liqs が 0（市場が動いていない）。
