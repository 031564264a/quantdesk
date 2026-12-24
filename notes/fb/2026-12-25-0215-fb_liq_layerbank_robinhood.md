# fb_liq_layerbank_robinhood：Robinhood Chain の LayerBank（Aave v3 型）の清算（12-25 02:10、builder-fable-pc）

型 × チェーンの表（notes/coverage/type_by_chain.md）の「LayerBank｜Robinhood Chain｜832,111｜無し」を埋めた。**paper の単位だけ（live/ は付けていない）**。

## 仮説
同じ Aave v3 型の清算（Morpho のフラッシュ → liquidationCall → Uniswap v3 型で売る → 返す。HyperLend・HypurrFi の勝者の形）は、Pool と売り場を替えれば LayerBank にも当たる。本番は共有の実行契約で組める。

## 測定
この PC の公開ノードは Robinhood Chain を読めない（12-25 02:03、`tools/rpc_quick.py robinhood --call eth_blockNumber` → CERTIFICATE_VERIFY_FAILED）。下は全部、scout-pc の依頼にサーバーの中継が答えた値（wiki の status/rpc_answers/、12-24 18:38〜20:20 JST）を読み直したもの。

| 何を | 答え（依頼の id の末尾） | 結果 |
|---|---|---|
| Pool の正体 | …-1707-…-2：provider 0x6758efc4…8969 の getPool()・getMarketId()・getPriceOracle() | Pool 0x433e21dc…ad43、"LayerBank Robinhood Core Market"、オラクル 0x0e128933…2ca1 |
| 資産と値段 | …-1735-…-3：getAssetPrice（8 桁ドル建て） | 8 資産。USDG 0.99999・WETH 1,562.9・0xcec185eb… 47,970（8 桁＝BTC の役）・18 桁の 5 つが 101.8〜739.3（株に見える。名前は未確認） |
| 設定 | …-1758-…-4：getReserveData の 1 語目 | 借りられるのは USDG（LT 85%）と WETH（LT 75%）だけ。ほかの 6 つは担保だけ（LT 60〜75%）。清算の報酬は全部 8%。**63 ビット目（フラッシュ可）は 8 つとも 0** |
| 預かり | 同じ：aToken の totalSupply() | USDG 926,480・WETH 590.5 枚（約 92.3 万ドル）・株に見える 5 つ 合計 約 2.6 万ドル・BTC の役 0.011 枚 |
| 借金 | …-1856-…-5・…-1955-…-6：借入トークンの総量 | USDG 約 42.8 万（scout の計算＝預かり − 現金。借入トークン 0x5685f0b2… の totalSupply は 501,338）・WETH 約 226 枚（約 35 万ドル）＝合計 約 78 万ドル |
| 清算のログ | …-1650・…-1707-…-2：LiquidationCall（チェーン全体、12-05 ごろの約 40 万ブロック）と Pool の直近 | 0 件。この Pool の清算者はまだ居ない |
| 借り手 | …-1955-…-6：Pool のログ 130,530,313〜130,545,001（115 件） | Borrow 6・Repay 20 は全部 1 人（0xb9e03f7f6413572461ee47fbedcc7e88070068eb）。健全度は未確認 |
| 1 ブロックの秒数 | ブロック 130,960,990（時刻 0x6b1481b7）と 145,600,311（0x6b2d00bc） | 約 0.11 秒（1 分 約 546 ブロック） |

USDG の借入トークンの総量（…-6 の最後の読み）は 0x74ba18d31a ＝ 501,338 USDG。scout の「約 42.8 万」（預かり − 現金）と 7 万ほど違う（読んだ時刻の差か、国庫の取り分）。どちらでも借金は 80 万ドル前後。

## 指示の 3 つの確認（どれも通らなかった → live/ を付けない）
1. **Pool のフラッシュローン：止まっている。** USDG の設定の下位は `…07d0 05 06 2a30 2134 1f40`、WETH は `…07d0 05 12 2a30 1d4c 1b58`。56〜63 ビットの 0x05 ＝ 有効＋借りられる、63 ビット目 ＝ 0。借りると Aave のエラー "91" のはず（実際の取り消しは依頼で確かめる）。
   借り先は Morpho Blue（0x9d53d5e3…、bots/fb_morpho_hold_robinhood と同じ番地）にした。USDG・WETH の残高は未確認。
2. **売り場：未確認。** Uniswap v3 の工場 0x1f7d7550…（sdk-core の ROBINHOOD、bots/arb_paper_robinhood と同じ値）から WETH/USDG のプールを引く作り。プールがあるか・深さは読めていない。株に見える担保の売り場は、たぶん無い（その担保の人は sim_revert_route になり、数えない）。
3. **送る係の CASH・NATIVE_CG に robinhood が無い**（12-25、`grep -i robinhood live/ai_live.py` が 0 行）。本番には足すことが**要る**：WETH 0x0bd7d308…（ラップした native かは未確認）を "price"、ガスの通貨は ETH。USDG は一覧の外なので、利益は同じ取引で WETH に替える作りにした。

依頼：`requests/rpc/builder-fable-pc-20261225-0215-layerbank-robinhood.json`（74 呼び出し）。symbol 8 つ、QuoterV2 の WETH9()・factory()、Morpho の USDG・WETH の残高、Pool の flashLoanSimple の取り消しの理由、工場の getPool 52 通り、借り手 1 人の getUserAccountData、LiquidationCall（直近 約 1,000 万ブロック）・Borrow（直近 約 200 万ブロック）のログ。

## 作ったもの
- bots/fb_liq_layerbank_robinhood（unit.py・manifest.yaml・テスト用の contracts/test/Mocks.sol）。土台は bots/fb_liq_hypurrfi_hyperevm で、変えたのは設定だけ（Pool・WETH・USDG・Morpho・工場 1 つ・手数料 4 つ・ETH の下限 100 ドル・L1 の分 0.01 ドル）。
- tests/test_fb_liq_layerbank_robinhood.py：21 本（anvil の 7 本を含む。偽の Pool・Morpho・プールで、試算の利益＝ owner が受け取る額、最低利益に 1 足りなければ取り消し、売れない道は数えない、を確かめる）。
- 前後：この Pool を見る単位 0 → 1。試算のプラス 0 → 0（まだ動いていない）。

## 結論
- paper で数を見る。期待値は小さい（月 0〜数ドル、分からない）。清算がまだ 1 件も無い市場で、借金の形は USDG ⇄ WETH。ETH が大きく動く日に、割れる人が出るかと、売り場・借り先が通るかが分かる。
- 取れなかった記録：無し（清算 0 件）。

## 残っている前提（オーナー・判定役・次の回へ）
- 答えが来たら：(a) Morpho に USDG・WETH があり、(b) WETH/USDG のプールが深ければ、live/live.yaml（`shared: executor` の 4 行）を足す。その前に送る係の CASH・NATIVE_CG に robinhood が要る（作り手は触らない）。
- Morpho に残高が無ければ、WETH/USDG のプールの flash swap（借入の通貨を先に受け取り、担保で払う。共有の契約の uniswapV3SwapCallback）に替える。まだ書いていない。
- 借り手の一覧：前もって入っているのは 1 人だけ。単位が 20,000 ブロックずつさかのぼる（チェーンは約 1.46 億ブロック。1 回 16 万ブロックで、全部読むのに 900 回ほど）。Pool の始まりのブロックが分かれば BACK_MAX を縮める。
- notes/coverage/type_by_chain.md の作り直しは、触ってよい範囲の外なのでしていない。

## 追記（12-25 02:35、earner-fable-pc）：依頼 builder-fable-pc-20261225-0215-layerbank-robinhood の答え（02:21 のサーバーの読み、ブロック 145,796,992。74 本のうち 15 本は「research の枠が無い」で未読）
| 未確認だった点 | 答え |
|---|---|
| Morpho（0x9d53d5e3…）の残高 | USDG 64,074,627・WETH 237.93 枚。USDG の借金（約 50 万）は全部借りられる。WETH の借金（約 226 枚）はぎりぎり足りる |
| Pool のフラッシュ | flashLoanSimple は "91" で取り消し（止まっている）。FLASHLOAN_PREMIUM_TOTAL は 5 |
| WETH がラップした native か | QuoterV2 の WETH9() ＝ 0x0bd7d308…（単位の WNATIVE と同じ） |
| 売り場（Uniswap v3 の工場の getPool） | WETH/USDG は 0.01%・0.05%・1% の 3 本（0x52e65b17…・0x69bfaf19…・0x5f009e07…）。担保 6 つ × USDG・WETH でも、読めた分で 32 本。**深さ（残高）は読んでいない** |
| 借り手 | 0xb9e03f7f…：担保 33,220.72 ドル・借金 23,254.50 ドル・健全度 1.214。直近 約 200 万ブロックの Borrow は 1,650 件あるが、借り手は 5 人だけ |
| 清算 | 直近 約 1,000 万ブロックで 0 件 |
残り：プールの深さ、live/ai_live.py の CASH・NATIVE_CG に robinhood を足すこと（足していない）、送る前の閉じ込めの確認が Robinhood の中継で通るか。この 3 つが済むまで live/ は付けない。
