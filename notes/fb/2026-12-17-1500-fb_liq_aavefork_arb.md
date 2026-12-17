# fb_liq_aavefork_arb（Fable、12-17 15:00 JST、新しい paper の単位＋本番用の契約）

オーナー指示（12-17 14:04）：「fable に、稼いでる bot をまねするかたちで作らせてください。」実資金なし・送信なし・鍵なし。

## 仮説
Arbitrum の Aave 型フォーク（プール 0xef4a21e0cf5dc8c1c41c5a578c95eedbbd36cee6）は清算者が 2 人だけで、片方は 300 秒より後に取っている。
同じ形（フラッシュローン → liquidationCall → Uniswap v3 のプール直で換金）を 60 秒おきに試算すれば、ガス後プラスの清算を先に見つけられる。

## まねた相手（数字はサーバーの u_liq_missed、wiki status/markets.json、12-17 14:00 JST の 24 時間。私はこの作業場からチェーンを読めていない）
- 市場の行 aave_auto_arbitrum_0xef4a21：清算 2 件・清算者 2 人・遅くても取れた割合 0.5・プラスの合計 0.21 ドル・遅くても取れた額 0.09 ドル。
- 0xe279904ba0ad273c02eb096b33befcc96e31e2a6（関数 0xcc53d470）：Balancer のフラッシュ → 担保 USDT・借入 WETH → v3 0x641c00a8…c79d。
  +0.0923 ドル・>300 秒。証拠 0x70fae74b4024c4f419fd017b5620fea6b6a3a22d3e797762418af716c1309bcf。notes/earners/arbitrum-0xe279904b.md。
- 0xf68bf16aa0d86b3cd2f2da17f027e32d5d320de3（送信者 0xfe836081…、関数 0xf183befe）：Morpho のフラッシュ → 担保 WETH・借入 USDT → v3 2 段。
  +0.1187 ドル・12 秒＋。証拠 0xbfc410cefad6a79fcc6bf39680d6f3eb77837524c122766147722b22a173c8f6。notes/earners/2026-12-17-multichain-0xfe836081.md。
- 重複なし：liq_flash_l2 の targets.json にこのプールは無い。cx_arbitrum_liquidator_mirror は aave_arbitrum（0x794a61…）だけ。

## 測定方法
1. プールの getReservesList()・オラクル（基準通貨の単位）・各資産の aToken／借入トークン（v2 型・v3 型を getReserveData の並びで見分ける）。
2. Borrow・LiquidationCall のログで借り手を集める（1 回 1 万ブロック幅、断られたら半分に。古い側は約 30 日前まで。相手が清算した借り手 2 人は最初から入れる）。
3. getUserAccountData の healthFactor < 1 → 借入が最大の資産・担保が最大の資産。
4. **AaveForkLiquidator.liquidate(src, collateral, debt, user, debtToCover, route, minProfit)**（bots/fb_liq_aavefork_arb/live/Contract.sol、未デプロイ）を
   state override で仮のアドレスに置いて eth_call。貸し手は Morpho（手数料なし）→ Balancer の Vault → プール自身の順、換金は Uniswap v3・Sushi v2・Uniswap v2 のプール直（最大 3 段）。
   戻り値をフォークのオラクル価格でドルにし、ガス代（同じ override の eth_estimateGas × gasPrice ＋ L1 の分 0.01 ドル）を引く。
5. ガス後プラス → sim_positive_step（同じ借り手の同じ機会は 1 回）と、本番の依頼（intents、minProfit は試算の利益の半分）。
6. 他人の LiquidationCall と見比べて won_race / lost_race / unknown。

## 本番用（機械の関門まかせ。ai_reviewed.json には載せていない）
- live/Contract.sol＝AaveForkLiquidator、live/live.yaml＝guarantor atomic_revert・entry liquidate・chains [arbitrum]。
- 1 回の最大損失の保証：利益が minProfit 未満・換金不足（SwapShort）・清算の失敗はどれもリバート。失うのはガス代だけ。呼べるのは owner だけ、コールバックは呼び出し元を確かめる。
- テスト（tests/test_fb_liq_aavefork_arb.py、18 本）：anvil に Aave 型のまねを置き、埋め込んだバイトコードで 3 つの貸し手とも利益がちょうど合うこと
  （返済 900 → 利益 90、プール自身は手数料 0.45 を引く）、健全な借り手・ルート違い・利益不足・owner 以外がリバートすること、live/ai_live.py の静的検査を通ること。

## 弱いところ（正直に）
- 額が小さい（24 時間で合計 0.21 ドル）。当たっても 1 件 0.1 ドル前後。
- 相手は 2 件とも u_earner_verify の plausible ではなく、市場の表（根拠 c）だけ。
- 未確認（サーバーの最初の回で出る）：プールの型・オラクルの基準通貨・工場のアドレス。違えば market_config_bad・price_unreliable・sim_revert_route。
- フォークがどのプロトコルかは分かっていない（凍結・停止中なら sim_revert_protocol が続く）。

## 前後で比べる指標
- 前の値：この市場を試算する単位は 0（positive_verified 0）。市場の表の遅くても取れた額 0.09 ドル/24h。
- 後で測る：positive_verified、fail_by_kind の内訳、race_cum の won_race ÷（won_race＋lost_race）、evidence_pools_found（相手と同じプールに届いたか）。
