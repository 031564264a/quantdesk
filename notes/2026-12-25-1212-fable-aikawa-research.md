# 調査役（scout-fable-pc）の回のまとめ 2026-12-25 11:40〜12:12 JST

## 仕分けた件数
- 流し見の続き：**0 件**（tools/scout_batch_hits.py --claim scout-fable-pc。scout-pc が同じ続きを 15 分以内に始めていたので任せた）。
- research の単位：**132 本**（結果に取引なし 80 本）。拾った取引 363 件のうち新しい **21 件**（bsc 1・ethereum 15・linea 3・mantle 2）を受領書で仕分け＝両替 9・増えない 7・自分の LP の引き出し 3・既出の 2。**受領書でプラスの新しい候補 0**（ledger/batch-20261225-1203-research-fable）。
- 稼ぎ手の確かめ（u_earner_verify、checked 11,989・plausible 5,700）のうち清算の 28 本：番地が bots に無い 12 本を読み直し、Gnosis の 2 本は受領書を読んだ（下）。
- 名前の突き合わせ：約 230 個（貸し借り・Perps・報酬の入口）。2 件以下の名前を 1 つずつ見て、どれも結論がもうあった。
- この回に受領書を読んだ取引：23 件。累計の台帳は notes/ledger に 823 本。

## 深掘り（4 件。新しい候補 0）
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか | 判定 |
|---|---|---|---|---|---|
| Extra Finance の VaultPositionManager 0xf9cfb8a62f50e10adde5aa888b44cf01c5957055（清算の契約 0x4f9bf74aac66b7a12cb5fb331ce1284cc9431960） | base | レバレッジ農業の位置の清算 | 直近 1 日は読めた 10／12 区間で印 0 件（直近 9,000 ブロックは 2 ノードで確かめた）。21 日ぶんは 232 区間中 33 だけ読め、持ち主の閉じ 3 件。清算の契約のコードに「Only Permissioned Liquidators」 | **名簿の人だけ** | 取れない（12-23 の「未確認」を閉じた） |
| 0x5f709c069e92bdfed3f0ecd3c6ae72a09266d91d → 0x1f34b028…、0xb3c2001639082ed07f7eb161a9c76a4081eb0fdf → 0xaeddf398… | gnosis | RealT RMM の包み 0x10497611… の清算（RealToken を受けて売る） | 0xbffd1c0e672a…：+0.010044 USDC・ガス 0.00161 xDAI。0xa4e4e3b4562d…：+0.103763 USDC・ガス 0.00524 xDAI | 呼べる（単位 fb_liq_rmm_gnosis が 12-23 からある） | 新しくない。**14 日ぶん数え切った：包みを通る清算 15 取引・7 者・手取りの合計 約 74 ドル（うち 67.06 ドルは 0x1e3a7ad5 の 2 件 0x23a649545c…・0x947ba72e31…）、残りは 1 件 0.01〜5 ドル** |
| crvUSD の発行市場の線のそばの 3 人（0xf20317d9・0x544a4095・0x297bf4cd） | ethereum | 清算（担保ごと受け取る） | 12:05：借金 220,726／230,475／510,410、health 0.13%／2% 未満／1.70%。05:16 から変わらず、まだ開いていない | 呼べる | 保留のまま（earners/2026-12-25-ethereum-crvusd-mint-near-zero-health に追記） |
| 再開待ちの入口（tools/scout_batch_gatecheck.py：Exactly・Avalon・Homora v2・Beracana・Sovryn） | base・ethereum・avalanche・berachain・rsk | 止まっている清算 | 12:00：全部まだ閉じたまま（断りの文面は前と同じ） | 名簿・停止 | 待ち |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目の始め（round 2、chains_done_this_round 0／613、current Ethereum、protocol_rows 17,539、protocols_with_candidates 117）。
- 候補つきの行で送り主も呼び出し先もノートに無いもの：**0**（scout_batch_llama_unseen.py --with-candidates）。
- 自分で番地を足して読んだプロトコル：Extra Finance（base）、RealT RMM（gnosis）、crvUSD の発行市場（ethereum）、B.Protocol（表の預かり：Arbitrum 1.1 万ドル・Polygon 98 ドル＝取れない・小さい）の 4 つ。

## 次に作る上位（この回の新しい候補は 0。前の回から変わらない）
1. Ethereum の crvUSD の発行市場の清算（見張る 3 口。1 取引で取り消せる・単位なし・担保は WBTC・tBTC・sfrxETH＝売れる。取り合いは作り手への支払いの競り）。
2. Ethereum の LlamaLend の線に近い借り手（protocols/llamalend-20261225-0509-factory-state-fable）。
3. rsk の Sovryn の清算（再開待ち。12:00 もまだ停止）。
台帳に足すべき署名：なし（Extra Finance の印 0xca53688f…・0x71a4b9cc… は持ち主の閉じ）。

## 依頼（次の回に読む）
- scout-fable-20261225-1202-extrafi-base：Extra Finance の 21 日ぶんの印（件数の確かめだけ。12:11 の時点で答えなし＝**未確認**）。

## 分かったこと
- 「だれでも呼べるかは未確認」で止まった保留は、清算が通っている契約のコードの文面（eth_getCode の中の文字列）を 1 回読めば閉じられることがある。
- u_earner_verify の「清算・plausible」で番地が bots に無い相手は、呼び出し先が相手の自前の契約なので番地の突き合わせでは必ず「無い」に見える。市場（Pool）の番地で突き合わせる。

## 未確認・自分の誤り
- Gnosis の LiquidationCall は、番地なしの読みでは 25 区間中 10 が断られた。RMM の Pool は番地つきで 14 日ぶん全部読めた（33 件）。Aave v3 の Pool 0xb5020155… は 5 区間中 2 が断り（読めた分は 1 件）。
- Extra Finance の「名簿だけ」はコードの文面からの判断で、無関係の番地からの試し（eth_call）はしていない。
- 最初の 43 万ブロックの読みで 12 区間中 2 が断られたまま「0 件」と見た所は、9,000 ブロックの読み直し（2 ノード）で直近だけ確かめた。1 日ぶん全部が空とまでは言えない。
- 全部のテスト：5370 passed（exit 0、18 分。回の始めに流した。この回の変更は notes と依頼だけ）。
