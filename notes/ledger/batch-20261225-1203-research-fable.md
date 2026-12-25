# research の単位の続き・レバレッジ農業の清算の測り直し（2026-12-25 12:03 JST、scout-fable-pc）

## research（止めた調査用の単位）
tools/scout_batch_research.py：research の単位 132 本（結果に取引なし 80 本）、拾った取引 363 件、まだ読んでいない取引 21 件（bsc 1・ethereum 15・linea 3・mantle 2）。
21 件は依頼にせず tools/scout_batch_quickrcpt.py（公開 RPC、受領書）で読んだ。**新しい候補 0。**

| 判定 | チェーン | 送り主 | 呼び出し先 | 件数 | 種類 | 差し引き（送り主＋宛先） | ガス(native) | 例の取引 |
|---|---|---|---|---|---|---|---|---|
| まねない（両替。既出 earners/bsc-0x0e331a29） | bsc | 0x0e331a29 | 0x663dc15d | 1 | swap | 0xbe9d1568 −0.116、USDT(0x8ac76a51) +17.96 | 1.98e-05 | 0x7546ed5b47… |
| まねない（CoW の決済＝solver の両替） | ethereum | 0x49406f6d・0x1b2e668d・0x5ed864e8・0x38e59dcc・0x0df73272 | 0x9008d19f | 8 | swap／flat | USDT +0.0196・+0.0019、DAI +0.000015、DAI +5.13／USDT −5.14、USDC +4.49／USDT −4.50、残り 0 | 1.7e-05〜1.2e-04 | 0x0354f97243… |
| まねない（増えない。ERC-4337 の束ね役） | ethereum | 0x4337…（5 者）・0x7b5cb95e | EntryPoint | 7 | flat | 0 | 1.1e-05〜2.1e-05 | 0x1c56c7a748… |
| まねない（LP の引き出し 0x02751cec＝自分の持ち分） | linea | 0xca0d8903・0xeab535f5・0xefbbe852 | 0x2abf4690 | 3 | 片側 | 0x77e73ec1 −1.2e10、0x17621186 +0.51〜0.68（6 桁）、0xe5d7c2a4 +0.0003 | 2.5e-05 | 0x053f35647f… |
| まねない（既出：12-19 13:25 のまとめ） | mantle | 0xefd516e9 | 0x0cc26940 | 1 | 片側 | WMNT +0.184 | 0.122 | 0x4337d40f52… |
| まねない（既出：12-20 03:40・12-25 05:33） | mantle | 0xdf4eeb1d | 0x9208b0db | 1 | loop | WMNT +0.850、ほか端数 | 0.613 | 0xa431c83f57… |

## 流し見の当たり
tools/scout_batch_hits.py --claim scout-fable-pc：scout-pc が同じ続きを 15 分以内に始めていたので、この回は任せて飛ばした（仕分け 0 件）。

## レバレッジ農業の位置の清算（Extra Finance、base の VaultPositionManager 0xf9cfb8a62f50e10adde5aa888b44cf01c5957055）
きっかけ：protocols/llama-20261223-1840-names-never-seen の「12-05 の半日に清算らしい印 24 件・1 件 3 ドル以下・だれでも呼べるかは未確認」のまま。14〜21 日で測り直す。
測った（公開 RPC・tools/rpc_quick.py、ブロック 74,881,920＝12-25 11:45 JST）：
- 直近 43 万ブロック（＝86,000 秒。Base は 1 ブロック 0.2 秒）の印：読めた 10 区間は 0 件（12 区間中 2 は断り）。直近 9,000 ブロックは publicnode と pocket の 2 つで空を確かめた。
- 21 日ぶん（39,000 ブロック × 232 区間）：**199 区間が断られ、読めたのは 33 区間だけ**。その中の印は 4 件（ブロック 66,856,517・66,912,224・66,974,860。0xca53688f… が 3、0x71a4b9cc… が 1）で、3 件とも 1 つ目の値が 10000＝持ち主が全部閉じた形（清算ではない見込み。受領書は古くて読めず **未確認**）。
- 依頼 scout-fable-20261225-1202-extrafi-base（番地つき・30 万ブロック × 30 本＝約 21 日）を出した。**未確認（RPC の依頼の答え待ち）**。
判定：**まねない のまま**（静かな日は 0 件。調査の表の預かりは OP Mainnet 51 万ドル・Berachain 4 ドル）。答えで 12-05 以外の日の清算の件数と相手だけ確かめる。

## 名前の突き合わせ（この回 約 230 個。notes/protocols・earners・ledger・fb で 2 件以下のものを 1 つずつ見た）
- 貸し借り（Tropykus・Keom・MachFi・Minterest・Aurelius・Sentiment v1・Rho Markets ほか）：どれも type_by_chain_skip か llama の表で「現金 0・担保率 0・名簿だけ」として閉じてあった。
- B.Protocol（安定プールが受け取った担保を割引で売る口＝BAMM）：調査の表では Arbitrum 1.1 万ドル・Polygon 98 ドル・Fantom 0＝**取れない（小さい）**。Ethereum の行はこの巡では表に無い（未確認）。
- tools/scout_batch_gatecheck.py（再開待ちの入口）：Exactly・Avalon・Homora v2（avalanche）・Beracana・Sovryn は **全部まだ閉じたまま**（12:00 JST）。

### 追記（12:11）：Extra Finance の清算は名簿の人だけ
12-23 のノートで清算 6 件が全部経由していた契約 0x4f9bf74aac66b7a12cb5fb331ce1284cc9431960（base、18,918 バイト）の eth_getCode の中の文面に **「Only Permissioned Liquidators」**、ほかに「route0 empty」「invalid routes」「pathLen 0!」＝運営の清算の契約で、名簿の人だけが呼べる。VaultPositionManager 0xf9cfb8a6…（18,698 バイト、代理ではない）の文面は Ownable・ReentrancyGuard だけ。
判定：**取れない（名簿だけ）**。「だれでも呼べるかは未確認」を閉じる。無関係の番地からの eth_call はしていない（清算の関数の形を知らないため。文面だけで判断＝読んだ値）。

## 稼ぎ手の確かめ（u_earner_verify）で「清算・plausible」の 28 本のうち、番地が bots に無い 12 本
runner.scoreboard.json の board.u_earner_verify.latest.cumulative：checked 11,989（plausible 5,700・no_profit 3,757・one_sided 1,440・native_unseen 622・own_funds 391・unverified 79）、plausible のうち清算 27・harvest 1。
番地が bots に 1 度も出ない 12 本（base 0x7882ee89・ethereum 0x68119328・gnosis 0x07bf3459／0x5f709c06／0x6c69c1e8／0xb3c20016／0xf25e1047・mantle 0x8705438f・mode 0xac775f18・optimism 0x1248ca2c／0x8312110f・sonic 0x631ec844）は、Morpho・Aave v3・Compound 型の清算者で、市場の側の単位がもうある（呼び出し先は相手の自前の契約なので番地では当たらない）。
Gnosis の 2 本は受領書を読み直した（公開 RPC、gnosis のブロック 49,951,314・49,959,094）：
| 送り主 → 契約 | 取引 | 何をしたか | 送り主の手取り | ガス |
|---|---|---|---|---|
| 0x5f709c06… → 0x1f34b028…（0xd55570cc） | 0xbffd1c0e672a11b9392d0c9036fde6cffe6bc7168b5da2b3a06a3080ccfa5861 | RealT RMM の包み 0x10497611… から RealToken 12 種（各 0.009〜0.048 個）を受け、12 の相手に WETH・USDC で売る。ログ 282 本 | **+0.010044 USDC** | 0.00161 xDAI |
| 0xb3c20016… → 0xaeddf398…（0xe415b345） | 0xa4e4e3b4562d6c2a23d09fbc3dfcaa3eb922362a563cf3afc091928e52309b69 | 同じ包みから RealToken 1 種 0.056 個 → 2 回替えて USDC | **+0.103763 USDC** | 0.00524 xDAI |
＝RealT RMM の清算（単位 fb_liq_rmm_gnosis が 12-23 からある）。1 取引 0.01〜0.10 ドル。**新しい候補ではない。**
Gnosis の LiquidationCall（印 0xe413a321…、番地なし、直近 241,920 ブロック＝14 日）は 25 区間のうち 15 だけ読め、RMM の Pool 0xfb9b4965… 4 件（清算者 3 者：0xb8404f25・包み 0x10497611・0xbfb7bbf7）・Aave v3 0xb5020155… 1 件。読めなかった 10 区間は **未確認**。

### 追記（12:14）：「だれでも呼べるかは未確認」で止まっていた保留のうち Sigma Money（bsc、f(x) v2 の写し）
PoolManager 0x0a43ca87954ed1799b7b072f6e9d51d88cca600e（実装 0xa9cab826b5b471bdcae7186cfe988327fe873929、24,078 バイト）：f(x) v2 と同じ入口の番号がある（liquidate 0xc1342574・rebalance 0x2bb6bc15／0x6e49db1c・redeem 0x2b83cccd・harvest 0x0e5c011e・fxBASE()）。paused()＝0。
無関係の番地（0x…dEaD）から liquidate(dEaD, dEaD, 1, 1) を eth_call → 取り消し 0xaaaf1ba7＝ErrorPoolNotRegistered()（登録された pool の番地を知らないので、呼ぶ人の確かめまで届いていない＝**未確認のまま**）。
fxBASE()＝0x2b9c1f069ddcd873275b3363986081bda94a3aa3（名前「Sigma Stability Pool」）：totalStableToken 469,200.87・totalYieldToken 2.839・totalSupply 469,104.54＝清算の元手になる安定プールは 約 47 万ドル。
判定：**保留のまま（小さい）**。次に読むなら、登録された pool の番地（PoolManager のログ）を取り、安定プールの liquidate・rebalance を無関係の番地から流す。

### 追記（12:16）：Gnosis の RealT RMM の清算を 14 日ぶん数え切った（fb_liq_rmm_gnosis の相手の手残り）
読み直し：Pool 0xfb9b496519fca8473fba1af0850b6b8f476bfdb3 の LiquidationCall（印 0xe413a321…）を番地つき・60,480 ブロック × 4 区間で全部読めた（gnosis 49,721,828〜49,963,748＝14 日。断り 0）。上の「25 区間のうち 15 だけ」はこれで置き換える。
- 印 **33 件・19 取引**。返した借金の合計 約 11,285 ドル（USDC 20 件・WXDAI 13 件）。印の中の清算者：RMM の包み 0x10497611… 17 件（7,008 ドル。担保は包みの預かり証 0xd3dff217…）、0xbfb7bbf7… 2 件（3,623 ドル）、0xfc0a99c2… 5 件（301）、0xf25e1047… 2 件（232）、0x6c69c1e8… 4 件（100）、0x1f34b028… 1 件（21）、0xb8404f25… 2 件（端数）。
- 包みを通る 17 件＝15 取引の受領書（公開 RPC、送り主＋宛先の USDC・WXDAI の差し引き。ほかの番地に残した分は見ていない）：

| 送り主 | 取引の数 | 返した借金（ドル） | 手取り（USDC＋WXDAI） | ガス（xDAI） | 例 |
|---|---|---|---|---|---|
| 0x1e3a7ad5… | 2 | 5,920.60 | **+67.06**（+52.16・+14.90） | 0.00001 | 0x23a649545c…（49,882,747）・0x947ba72e31…（49,883,001） |
| 0xdb913583… | 2 | 430.42 | +6.02 | 0.111 | 0x837c3c1c07…（49,933,499） |
| 0x07bf3459…（契約 0x6c69c1e8・0xf25e1047） | 6 | 346.96 | +1.07 | 0.0059 | 0xbefb6ce30c…（49,940,930） |
| 0xb3c20016… | 1 | 3.49 | +0.10 | 0.0052 | 0xa4e4e3b456… |
| 0x5f709c06… | 1 | 21.71 | +0.01 | 0.0016 | 0xbffd1c0e67… |
| 0x9cacc286…（契約の作成の中で清算）・0x5c5baf14… | 3 | 285.11 | 0（送り主・宛先には残らない） | 0 | 0xbd46fe904b… |

＝**14 日で 15 取引・7 者・手取りの合計 約 74 ドル、うち 67 ドルは 0x1e3a7ad5 の同じ日の 2 件**（fb/…fb_liq_rmm_gnosis の根拠の 2 取引と同じ）。残りは 1 件 0.01〜5 ドル。

### 追記（12:16）：うちの単位との突き合わせ
status/runner_ds.scoreboard.json の fb_liq_rmm_gnosis：runs 2,448・positive 0・race_cum は lost_race 8／won 0／unknown 2。last_takes の 5 件（0xa2025f00…・0xc277446b…・0xbffd1c0e…・0xfd65a93c…・0xa4e4e3b4…）は上の表の取引と同じで、相手の手取りは 1 件 0.01〜0.10 ドル＝**負けた 8 件で逃したのは合計 約 1 ドル**。大きかったのは 12-23 より前の 0x1e3a7ad5 の 2 件（67 ドル）だけ。
