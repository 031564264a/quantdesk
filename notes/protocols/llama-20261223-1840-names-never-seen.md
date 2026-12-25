# 名前がノートに 1 度も出ていなかったプロトコル 8 つ（2026-12-23 18:40 JST、scout-pc）

**やり方**：DefiLlama の調査の表（status/llama_survey、全チェーン）の名前を、notes と bots の全文の語と突き合わせ、続けて出たことの無い名前だけを種類ごとに TVL 順に並べた。そこから「外の人に報酬や割引が出る作り」のものを選び、契約を公開 RPC で読んだ。

| プロトコル | 読んだ契約 | 測ったこと | 判定 |
|---|---|---|---|
| **f(x) Protocol（fxUSD）** ethereum、26.8M ドル | PoolManager 0x250893ca4ba5d05626c785e8da758026928fcd24 | 値下がりの日に組み替え 41 件、だれでも・元手なし。残るのは 0〜3 ブロック | 取り手あり・保留（earners/2026-12-23-ethereum-fxusd-rebalance） |
| **Angle（EURA・USDA）** ethereum、1.4M | EURA の引き換え口 0x00253582b2a3fe112feec532221d9708c64cefab、USDA 0x222222fd79264bbe280b4986f6fefbc3524d0137 | EURA → EURC が **手数料 0 で 1:1**（quoteIn で 1,000 → 1,000、50 万 → 50 万）。26,664,000〜26,691,999 の約 3.9 日に約 40 回使われた。裁定の bot 5 件の手取りは 1 回 0.0001〜0.0008 WETH（下の注） | 取り手あり・まねない（端数、10 者前後の取り合い） |
| Alpaca（レバレッジ農業）bsc、表では 19.3M | BUSD の金庫 0x7c9e73d4c71dae564d41f78d56439bb4ba87592f ほか 5 個 | BUSD の金庫は vaultDebtShare()＝0、最後の利息の計算は 2024 年 2 月。ほかは借金 0 が 4 個、BNB の金庫（0xd7d069493685a581d27824fc46eda46b7efc0063）が 14 BNB | 取れない（清算する建玉が無い。BNB の 14 は建玉まで見ていない） |
| Extra Finance（レバレッジ農業）base・optimism | VaultPositionManager 0xf9cfb8a62f50e10adde5aa888b44cf01c5957055 | base の 12-05 の半日に、清算と見られるイベント 24 件（1 件ごとに 5% ずつ、報酬らしい欄は 0.05〜1.45 USDC ＋ 同じくらいの WETH）。読んだ 6 件は全部が同じ契約 0x4f9bf74aac66b7a12cb5fb331ce1284cc9431960 経由。optimism は 0 件 | 取れない（12-25 12:10：清算の契約 0x4f9bf74a… のコードに「Only Permissioned Liquidators」＝名簿の人だけ。直近 1 日の印 0 件。ledger/batch-20261225-1203-research-fable） |
| IPOR Derivatives ethereum | ルーター 0x16d104009964e694761c0bf09d7be49b7e3c26fd | 読めた約 20 万ブロックでイベント 3 件だけ（読めない区間あり） | 取れない（満期の精算をする相手がほぼ居ない） |
| Lazy Summer ethereum | 競売 Raft 0xeccd16aa1ae0b32b231a3b5ffe8567abf68616e2（FleetCommander の raft() から） | 読んだ 5 個の金庫のうち 2 個は残高 0、ほかは 10,303 USDC・31.9 ETH・22.0 ETH。競売の件数は **未確認**（ログの依頼は中継の予算切れで空） | 保留（元が小さいので報酬の売りも小さい） |
| Stader（SD の競売）ethereum | Auction 0x85a22763f94d703d2ee39e9374616ae4c1612569 | nextLot()＝1、lots(1) は空＝**一度も競売が無い** | 取れない |
| Rocket Pool（RPL の競売）ethereum | RocketAuctionManager 0x1a2f00d187c9388fda3bf2dc46a6b4740849ecce | getLotCount()＝0、残り 0 | 取れない |

## Angle の注（受領書を読んだ 11 件のうち bot の 5 件）
| 取引 | 量 | 受け取り | ガス |
|---|---|---|---|
| 0xcc44b6916567d2bf70262c17d48d79d26732b926b03652fbff1ca4d9033c681c（0xa0f1c3ad） | 2,396 EURA | 0.0008 WETH | 0.000044 |
| 0x06df7619bc39d1f3aa8e613da594a2da71790a9f1f44aaf489c0679b2e095503（0xe08d97e1） | 1,074 | 残高 +0.000118 ETH | 0.000041（込み） |
| 0x9339857a1a9f789e909ed9068e20e924e3385f755f4faa2f714d936ddc6458b2（0xd4af8c3f） | 2,137 | 0.85（0x39b8b638。名前は見ていない） | 0.000036 |
| 0x390ec6c4d6f6f5c68e6cfaec044c3473c9ed4e110883b0b020a7700c5a9f2465（同じ） | 891 | 0.12（同じトークン） | 0.000063 |
| 0x0296783cc4f7c4194ec8c588ed883f506d46b7e9db41adb6980c0a21a667e916 | 117 | 0.0001 WETH | 0.000048 |
- 18:24 の値段：500 USDC → 466.71 EURA、500 EURC → 534.26 USDC。回すと 498.7 USDC＝赤字。12-05〜06 の 16,000 ブロックでもいちばん大きい引き換えは 9,008 EURC。
- EURA の引き換え口には EURC が 841,465 枚あり、全員で分ける引き換え（quoteRedemptionCurve）は 1,000 → 812.6 EURC ＋ bC3M 2.258。1:1 の口が空くまでは 1:1 のほうが得。

## 足あと 2 回目（12-05 に清算した相手が受け取ったトークン、依頼 1720-footprint2 の答え）
- 読めた：abstract・astr・berachain・bob・core・frax・hdx・linea・mantle・metis・ethereum・avalanche・plasma・soneium・sonic。anubi・boba・doma・eni・hemi・imx・kub・mode は 0 件。bsc・optimism・polygon・okb は答えがエラー（0 件ではない）。
- 番地がノートに無かった清算の市場：
  - core：Compound v2 型（Comptroller と見られる 0xaba65b87ebedb2d753b37aececd1e168341ee0dd。市場 0x92b609b64258dd92d1d47ec9bdc3c800fe4f6c96・0x2f98cec447ece713ef166bd5f76139d66c141bf3）。8 取引。チェーン全体の TVL が約 27 万ドル → まねない（小さい）。
  - astr：0x90384334333f3356efdd5b20016350843b90f182（Aave v2 型）→ まねない（表で最大の貸し借りでも 11.7 万ドル）。
  - frax：0xd76c827ee2ce1e37c37fc2ce91376812d3c9bce2（Aave v3 型、資産 13 個。dTRINITY と推定、未確認）。表の TVL は 19.6 万ドル → まねない。
  - linea：0xbdaa004a456e7f2daff00ffcdcbead5da27b7966（Aave v2 型）2 件・0x9b4971ac84054597eded7dc7b4b7e8a0c90753b5（Compound 型）ほか → 額は未確認。
  - ethereum：受領書 62 件（58 件は読めず）。Fluid の金庫 5 個など。額は未確認。
