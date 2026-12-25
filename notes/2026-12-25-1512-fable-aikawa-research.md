# 調査役（scout-fable-pc）の回のまとめ 2026-12-25 14:43〜15:12 JST

## 仕分けた件数
- 流し見の続き：**15,756 件**（送り主×呼び出し先 4,367 組・37 チェーン。tools/scout_batch_hits.py --claim scout-fable-pc、12-25 12:09 より後の分。ledger/batch-20261225-1444-hits-fable）。深掘り候補 7 組の受領書 21 件を読み、**7 組とも両替**（出入りが両側。base 2・ethereum 3・katana 1・robinhood 1）＝新しい候補 0。
- research の単位：**132 本**（結果に取引なし 81 本）。拾った取引 336 件のうち新しい **151 件**（19 チェーン）を受領書で仕分け＝両替 92・片側の受け取り 28・増減なし 20・native を払う両替 6・払いだけ 5。**受領書でプラスの新しい候補 0**（ledger/batch-20261225-1458-research-fable）。
- 台帳（event_ledger）の行で番地がノートに無いもの：12 行（全部 harvest）。robinhood 4・pls 5 は受領書を読んで「まねない」（ledger/batch-20261225-1455-skim の下の表）。
- 償還の印の読み：Mezo 14 日（32 区間・40 件）、Ethereum の Liquity v2 44 日（33 区間・248 取引）、BaseRateUpdated を番地なしで 20 チェーン。
- この回に受領書を読んだ取引：21＋151＋40＋239＋6＋11 ＝ **468 件**。台帳のノートは notes/ledger に 831 本。

## 深掘り（meta の伝言：清算以外で、勝者の直近 14 日の手残りを数字で）
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| 0x2781f2963131728247d619fbabd99e3062bebf2c → 0x7cae3237…（ほか 0x109b455f・0x1be77f36・0x4653fd88） | mezo | MUSD（Liquity v1 型）を BTC で買って償還 | 14 日で償還 40 件（全部読めた）。買って償還する 4 者の手取り 計 **+52.7 ドル**、うち 0x2781f296 が 11 件 **+0.00113067 BTC ≒ 51.8 ドル**（最大の 1 件 0xb2f03340… が 31.0 ドル）。手数料は払い出しの 0.75% | 呼べる（redeemCollateral 0x3db23605 を直接呼んだ例あり）。元手は 1 回 最大 0.0212 BTC | まねない寄り（小さい・同じブロックの取り合い）。earners/mezo-2781f296 |
| 0x1ab584b03ad2ddbaf90a68b8904aae6915d2a37f → 0x9295dcea…（0x0196a8a9） | ethereum | BOLD（Liquity v2）を 0.953 で買って 3 つの枝で償還し、担保を売る | **直近 14 日は 1 件だけ：0x6e3559b7…、+0.114453 WETH − ガス 0.000927 ＝ 約 +0.1135 ETH**。その前の 30 日は 247 取引で、36 日前の 38 ブロック（7.6 分）に 90 件・18 送り主・BOLD 301 万。上位 4 者の概算 計 約 2.6 万ドル（値段は 1 点の流用） | 呼べる。0x9295dcea は自分の WETH 約 6.0 を使う（借りて同じ形にできるかは未確認） | 保留（まれ・取り合い）。earners/ethereum-1ab584b0 |
| BaseRateUpdated(uint256) を番地なしで（tools/scout_batch_baserate.py） | 20 チェーン・各 60,000 ブロック | Liquity 型の償還を印だけで探す | 全部読めた 12 チェーンと hyperevm 11/12（arbitrum・optimism・gnosis・celo・mantle・katana は確かめた空。plasma は 12 区間とも・hyperevm 9・scroll 3・linea 3・ink 2・sonic 1・berachain 1 区間が「確かめられない空」）。印が出たのは berachain 4 契約 11 件・hyperevm 1 契約 2 件・linea 1 契約 1 件 | — | 新しい相手 0：berachain は scout-pc の earners/2026-12-25-berachain-nect-redeem（0xb982ead9 は 1 回 1 NECT）、hyperevm は fb_keeper_felix_hyperevm、linea は fb_redeem_zkusd_linea にある。**読めなかった：base 5/12・bsc 7/12・avalanche 6/12・polygon 6/12・unichain 0・monad 1・sei 0 ＝未確認** |
| Beefy の harvest（robinhood の 4 戦略・pls の写しの 5 戦略） | robinhood・pls | harvest を呼んで取り分をもらう | robinhood：取り分 0.00000012〜0.00000091（0x0bd7d308…）に対しガス 0.000082〜0.000098。pls：+166／+3,790 PLS（0.02 ドル未満） | 呼べる | まねない |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目の始め（round 2、chains_done_this_round 0／613、current Ethereum、protocol_rows 18,199、list_rows_seen 17,960／18,829、**protocols_with_candidates 135**（前の回 117））。
- 候補つきの行で送り主も呼び出し先もノートに無いもの：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。増えた 18 行はほかの調査役のノートで埋まっていた。
- 自分で番地を足して読んだプロトコル：Mezo の MUSD（TroveManager 0x94afb503…）、Liquity v2（CollateralRegistry 0xf949982b…）の 2 つ。

## 次に作る上位（作り手へ。この回の新しい「すぐ作れる」候補は 0）
1. Ethereum の Liquity v2 の償還（0x1ab584b0 の形。1 取引で取り消せる・止めてある redeem_paper_liquity2 は手数料しか見ていない・担保は WETH／wstETH／rETH で同じ取引の中で売れている。ふだんは 0 件、BOLD が 0.95 前後まで割れた時だけ）。証拠：0x6e3559b71a37c4d71219af25a0cba875bdb441001d8a38848af58ee44431fceb。
2. Mezo の MUSD の償還（fb_redeem_* の型の行き先。14 日 52.7 ドル・3〜4 者の取り合い。受け取るのは native の BTC。Mezo の外へ出す道は未確認）。証拠：0xb2f0334015bbdc4631c0413daeb54132a90facb7814cded861852d1ced3bd832。
3. 前の回から変わらない：Ethereum の crvUSD の発行市場の清算（見張る 3 口）、LlamaLend の線に近い借り手、rsk の Sovryn（再開待ち）。
台帳に足すべき署名：**BaseRateUpdated(uint256)**（0xc454ee9b…。v1・v2・分家の償還が 1 つの印で拾える。v2 の償還は今の台帳に出ない）。

## 依頼（次の回に読む）
- scout-fable-20261225-1444-hits-<chain>（4 本）・scout-fable-20261225-1445-research-<chain>（19 本）：この回に公開 RPC で読み終えた分と同じ取引（「依頼済み」の印）。
- scout-fable-20261225-1505-liquity2-redeem-ethereum：Liquity v2 の 248 取引。公開ノードで not_found だった 9 件の残り。
- scout-20261225-1455-skim-fuse：fuse の Compound v2 型の清算 1 件（保留）。

## 分かったこと
- 台帳に印が無い手口（v2 の償還）は、「止めてある単位が機会 0」のまま、勝者の数字がだれにも数えられずに残る。償還のたびに出る別の印（BaseRateUpdated）で 44 日ぶんが 33 回の読みで数えられた。
- 償還の稼ぎは「毎日少し」ではなく「割れた数分に集中」（Liquity v2 は 44 日のうち 38 ブロックに 36%）。直近 14 日だけを見ると 1 件、という数字と両方書かないと大きさを見誤る。
- Mezo のように担保が native のチェーンでは、払い出しは Transfer に出ない。印の「払い出し − 手数料」から、払った側の Transfer とガスを引く。

## 未確認・自分の誤り
- Liquity v2 の上位 4 者の 2.6 万ドルは概算（WETH 1,480 ドル・rETH ×1.134・wstETH ×1.23 を全期間に流用、stETH ほかは 0 と数えた）。枚数は受領書の値（例：0xabf7c7ec… rETH +0.400875、0x3102cb8d… rETH +1.170220）。
- 0x0000000000be226a… を使う 13 送り主・52 取引（ガス 0.770 ETH）は、手取りが受領書の送り主＋宛先に出ない。勝ち負けは未確認。
- Mezo の 0x1be77f36 の 11 件は手取りが −ガスに見える。利益の出し先は未確認。
- 番地なしの読みの最初の回で「確かめられない空」を数えていなかった。道具にして読み直し、上の表に区間の数を書いた。
- Mezo のノートを最初に CRLF・時刻違いで push し、次のコミットで直した。
- 全部のテスト：5445 passed（exit 0、約 15 分。回の始めに流した）。この回の追加は tools/scout_batch_baserate.py と tests/test_scout_batch_baserate.py（3 passed）。
