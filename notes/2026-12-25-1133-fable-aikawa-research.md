# 調査役（scout-fable-pc）の回のまとめ 2026-12-25 11:04〜11:33 JST

## 仕分けた件数
- 流し見の続き：**3,760 件**（1,770 組・34 チェーン。12-25 10:22 より後の分、--claim scout-fable-pc。ledger/batch-20261225-1104-hits-fable）。深掘り候補は 1 組（ethereum 0xe6bb8230、自分あての 0xe9ae5c53）→ 受領書 3 件を読み、USDT で新しいトークンを買う利用者＝まねない。
- 流し見の全部の日（12-18〜12-25、948,473 件・27,815 組）を「8 日で 3 回以上・合計 50 ドル以上・ガス 1 割未満・番地がノートの本文に無い」で拾い直し：**252 組**。新しい例の受領書を 1 件ずつ読んだ（252 件）：両替 217・払うだけ 20・増えただけ 7・動きなし 6・未読 2。増えただけ・動きなしの 13 組は全部 DEX の裁定の bot（native の残りは前後のブロックの残高で確かめた）。**清算でない元手なしの相手は 0**（ledger/batch-20261225-1120-quiet-fable。道具 tools/scout_batch_quiet.py・quietcheck.py）。
- 間をあけて繰り返す組（scout_batch_regular）：201 組のうち番地がノートに無い 43 組、上位 22 番地の受領書を読んだ：全部が利用者の両替・預け入れ・運営者の harvest・bot の裁定。
- 台帳で番地がノートに無い行 13・借り手 7 人（scout_batch_unseen）：借り手 7 人は全部 DEX の裁定（1 回 0.01〜0.7 ドル）。PulseChain の写しの G-Lend（Compound v2 型）と Exactly を初めて読んだ（下）。
- research の単位：**132 本**（結果に取引なし 80 本）。拾った取引 367 件のうち新しい 53 件（9 チェーン、依頼 scout-fable-20261225-1104-research-*。11:07 に出して 11:26 には答えがあった）→ 32 組：深掘り候補 1（optimism 0xa79c12bc、WETH +0.00000004＝小さい）、値段待ち 18、まねない 13。**受領書で差し引きがプラスと言えるものは 0**（ledger/batch-20261225-1127-research-fable）。
- この回に受領書を読んだ取引：約 480 件（252＋22＋10＋53＋sDOLA 22＋Vortex 16＋Fei 57＋Lybra 16＋その他）。

## 深掘り（清算でないもの。元手なし・1 取引・14 日に 3 回以上の相手を探した）
| 相手 | チェーン | 手口 | 測った数字（14 日＝ブロック 26,603,567〜26,704,367） | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| Inverse の sDOLA 0xb45ad160… の buyDBR | ethereum | 溜まる DBR を時間で下がる値段で買い、DEX で売る | 550 回・買い手 11 者。いちばん多い 0x4a645ac8（315 回）の 1 回の残りは DOLA 0.025〜0.101、ガス 0.000014〜0.000061 ETH（0.02〜0.10 ドル）。例 0x399f7e0f7b…・0x2319b5cdcd… | 呼べる・借りて 1 取引 | 取れない（残り ≒ ガス。protocols/ethereum-inverse-sdola-dbr-auction） |
| Bancor の CarbonVortex 0xD053Dcd7… | ethereum | 手数料の売り出し（時間で下がる値段）と execute の報酬 0.5% | 買い 10 回・買い手 6 者：売れた額 − Vortex への払い − ガス＝0.000002〜0.000346 ETH（最大 0.54 ドル、0x7b471fe70de1…）。execute 6 回・4 者：残り WETH 0.00003〜0.001175（最大 1.8 ドル、0xcdc8e0bd151f…） | 呼べる・借りて 1 取引 | 取れない（protocols/ethereum-bancor-carbon-vortex。分家は TVL が 1 桁以上小さい） |
| Fei の DAI の窓口 0x7842186C…（12-23 のノートの読み直し） | ethereum | 1:1 の窓口と DEX の差 | DAI の残高 2,775,978。62 回・37 組。利用者の両替 13・一般の裁定 bot の途中の 1 本 44 | 呼べる・借りて 1 取引 | まねない（速さ。protocols/ethereum-fei-dai-psm） |
| Lybra V2 の wstETH・WBETH の金庫 0x5e28B585…・0xB72dA4A9… | ethereum | 清算（peUSD で払う） | 14 件、全部 0x4545e978…。1 件の上乗せ 0.1〜0.35 ドル。RigidRedemption は 0 本 | peUSD を先に持つ | まねない（小さい） |
| PulseChain の G-Lend（Comptroller 0xf22874f4…）と Exactly の写し 0x660e2fc1… | pls | 清算（写しのチェーン） | 0x4e824a39 が 1 取引（0x7957704e3e51…）で 約 2.2M PLS＝約 11.4 ドル。残りの借金は USDT 21,788＋USDC 13,915＝約 23 ドル | 呼べる | 取れない（残りが小さい） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目に入った所（round 2、chains_done_this_round 0／613、current Ethereum、protocol_rows 17,419、protocols_with_candidates 108）。1 巡目は 610／613・TVL 100% で終わっている。
- 候補つきの行で送り主も呼び出し先もノートに無いもの：**0**（scout_batch_llama_unseen.py --with-candidates）。
- 自分で番地を足して読んだプロトコル：Inverse の sDOLA、Bancor の CarbonVortex、Fei の PSM、Lybra V2 の 2 金庫、PulseChain の G-Lend・Exactly（計 6。判定は上の表）。Carbon の行（Sei 32.1 万ドル・Celo 0.55 万・Coti 0.59 万）は no_logs・chain_unreachable のまま＝小さいので読まない。

## 次に作る上位（この回の新しい候補は 0 件。前の回から変わらない）
1. Ethereum の crvUSD の発行市場の清算（見張る 6 口。earners/2026-12-25-ethereum-crvusd-mint-near-zero-health）。1 取引で取り消せる・単位なし。
2. Ethereum の LlamaLend の線に近い借り手（protocols/llamalend-20261225-0509-factory-state-fable）。
3. rsk の Sovryn の清算（再開待ち）。
台帳に足すべき署名：sDOLA の Buy 0x89f5adc174562e07c9c9b1cae7109bbecb21cf9d1b2847e550042b8653c54a0e（競売）、Lybra の清算 0xb59dc973…（liquidation）。どちらも額は小さい。

## 分かったこと
- 流し見の当たりは、回数の敷居を下げても（8 日で 3 回）新しい型が出ない。「純益」に見える 252 組の 86% は両替の値段の付け違い。**流し見からはもう出ない。**
- 名前がノートに 0 件の仕組みを 100 個ほど並べて読んでも、時間で下がる競りは Ethereum では 6〜11 者がガスと同じ額まで詰めている（sDOLA・Vortex）。

## 未確認・自分の誤り
- Fei の窓口は 12-23 16:00 に読まれていた。契約の名前（SimpleFeiDaiPSM）で引いて 0 件だったので読み直してしまった（番地で引けば出た）。
- ノートの時刻を 2〜5 分先に書いた所を 6 つ直した（sDOLA・Vortex・Fei・仕分けの 2 つ・軸の表）。
- 公開ノードの予算切れで読めなかった受領書 10 件（quiet の 2・sDOLA の 3・Fei の 5）、Vortex の買い 3 件の払いの額。
- 全部のテストは回の途中で回し始め、push は結果を待たずに出した（ノートと読むだけの道具 2 本）。結果は報告に書く。
