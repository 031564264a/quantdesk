# 偵察役（scout-fable-pc）の回のまとめ（2026-12-25 16:00〜16:31 JST）

## 仕分け（0・0.5・1）
- 流し見の続き（--claim scout-fable-pc、12-25 15:19 より後）：当たり **3,020 件**・1,482 組・33 チェーン（集計に使った当たり 170,038 件）。判定：台帳にあり 705・台帳にあり（呼び出し先）693・小さい 43・公開の入口 19・確かめ済み 22・**深掘り候補 0**（notes/ledger/batch-20261225-1601-fable-hits.md）。
- research の単位：**132 本**（結果に取引なし 82 本）、拾った取引 327 件、新しい取引 16 件（ethereum 15：ds_scout_bundler_profit・ds_scout_cow_settlement、soneium 1：ds_scout_crash_liq_leftovers）。受領書 16 件を公開 RPC で読んだ：ERC-4337 の束ね役 6・CoW の決済 8（許可制の solver）・soneium の清算 1（0x43226d3e → 0xb356aec2、+0.00031 WETH。notes/earners/soneium-0xb356aec2.md に既出）＝**新しい候補 0**。依頼は出していない（読んだ後に消した）。
- 台帳（event_ledger の top 600・flash_borrowers 400）で番地がノートに無い行：**0**（tools/scout_batch_unseen.py）。
- 前の回の依頼の答え：scout-fable-20261225-1535-ajnareserve（11 本）は ethereum 13 件（前の回に公開 RPC で読んだ分と同じ印 0x3dacf6b1 4・0x21157129 9）、gnosis・hemi・linea・mode・optimism は **0 件**、arbitrum・avalanche・base・bsc・polygon は全区間エラー（未確認のまま）。scout-fable-20261225-1540-baserate（6 本）は monad の 7 区間が 0 件、ほかは全区間エラー（未確認のまま）。判定（Ajna の準備金の競売＝まねない）は変わらない。
- 台帳のノートは notes/ledger に 841 本（この回 ＋2）。この回に仕分けた件数：流し見 3,020 ＋ research 327 ＋ 足あとの WETH の受け取り 924 本（出どころ 303 個）＋ 窓口・板の印 599 件 ＝ **約 4,870 件**。

## 深掘り（清算以外・勝者の手残りを数字で）
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| 0xf68e445f9883e5292d62846ea96e196e653d8f6c → 0xc48a8ba454f3ff4c9bfc7552e37a9e45be1df231（受け取り口 0xeefeed1a9bf26f53753e301f27c78219dd3ff641）ほか 11 者以上 | ethereum | BTCD を V3 の池で後払いで受け、窓口 0xc60f6892… で WBTC・USDC に払い戻して売る | 21 日で入口 172 件・12 者以上。0xc48a8ba4 の受領書 30 本：受け取り 18.44 ドル・ガス 12.50 ドル・**手残り +5.95 ドル**（どの回も受け取り ≒ ガスの 1.1 倍）。証拠 0x2e0dab2846e0b713ea20d15eae7a878639f6b51ff6fe73ff512c3b31956f1dc3 | 呼べる・元手なし（池の後払い） | まねない（利益の約 9 割をガスで払う取り合い）。notes/protocols/ethereum-btcd.md |
| 0x559cedf006cd7753bdc6fcc674611c458c92ce4a（送り主 0xbe866376…）・0xe08d97e151473a848c3d9ca3f323cb720472d015 ほか | ethereum | Swapboard（指値の板 0x000000da7bb4b2a9e3e80e9a4d4157e26ca6189b）と AMM の差 | 約 24 日で約定 79 件・注文 4 本。0x559cedf0 の 9 取引で **+0.004490 ETH**（うち 1 本が +0.004116）、0xe08d97e1 は 35 取引の入った 1 ブロックで +0.000063 ETH。証拠 0x5e14b3b72bc0389b99817b7224c9f9cc75a544d7cde4a3aac5e794b9fb8ae417 | 呼べる・手持ちの ETH | まねない（24 日で 約 7 ドル・4 者以上）。notes/ledger/ethereum-0x000000da.md |
| 0xd1c6aca7ea7ed44e1873dafa054c28ceb690c7eb（送り主 0x5aca530c…） | ethereum | 足あと 3 日ぶん（WETH の受け取り 400 本・出どころ 113 個） | 見本 5 取引の印は全部 DEX・プール（Morpho の無料の借り入れ → 両替の輪） | — | まねない（輪の裁定だけ。知らない仕事は無かった） |

## DefiLlama の調査（llama_survey）
- index.json：2 巡目（round 2、chains_done_this_round 0／613、tvl_share_done 0、current Ethereum、protocol_rows 18,499、list_rows_seen 18,260／18,829、protocols_with_candidates **139**（前の回 136））。
- 候補つきの行で送り主も呼び出し先もノートに無いもの：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。呼び出し先だけがノートに無い行は 10。そのうち TVL の大きい順に 4 件を読んだ（notes/protocols/ethereum-btcd.md）：btcd＝取り手あり・まねない、benddao＝まねない（自分の預けの受け取り）、spark・flying-tulip＝取れない（プロトコル自身の FT の買い戻しの係）、8lends（base）＝未確認（公開 RPC が 22 区間中 16 断った）。
- 候補の無い行の理由の内訳は前の回と同じ（index.json の by_reason 16 種。この回は数え直していない）。

## 次に作る上位（作り手へ。この回の新しい「すぐ作れる」候補は 0。前の回のまま）
1. Ethereum の Liquity v2 の償還（BOLD が 0.95 前後まで割れた時だけ・1 取引で取り消せる）。証拠：0x6e3559b71a37c4d71219af25a0cba875bdb441001d8a38848af58ee44431fceb。
2. Mezo の MUSD の償還（fb_redeem_musd_mezo がある）。証拠：0xb2f0334015bbdc4631c0413daeb54132a90facb7814cded861852d1ced3bd832。
3. Ethereum の crvUSD の発行市場の清算（見張る 3 口）。前の回から変わらない。
台帳に足すべき署名：BTCD の窓口 0xc60f6892973934c93ade915d5c249f10d4ece7b4 の 0xa80df14a…・0xa0b01d91…（印の名前は未確認。21 日で 261 件）。Swapboard の約定 0x9ac00b4f…（量が小さいので優先は低い）。

## 仮説・測定・結論
- 仮説：何でもやる係の足あと（WETH の受け取りの出どころ）から、プールでない出どころを拾えば、台帳に無い仕事が出る。
- 測定：2 者・3 日ぶん 924 本の出どころ 303 個のうち、番地がノートに無いもの 227 個、そのうちプールでないもの 48 個。新しい仕組みは Swapboard の 1 つ（約 7 ドル／24 日）。調査の表からは BTCD の払い戻し（12-21 に「増えていない」で閉じていたが、利益は別の受け取り口に出ていた）。
- 結論：どちらも取り手が 4〜12 者いて、手残りはガスの 1 割ほど＝まねない。前の「口座が増えていない」は受け取り口を見ていなかった。同じ理由で閉じたほかの候補は見直す価値がある。

## 未確認・注意
- BTCD：0xc48a8ba4 の 43 本のうち 13 本、0x9b6f014b 経由の 89 件、値下がりの日の差、発行の向き。Swapboard：22 区間中 4 区間、0x559cedf0 の 2 取引。
- 1 ETH 1,480 ドルは前の回の値の流用。
- tools/scout_batch_nonce_trail.py は 0xbe866376（5 時間で 72 取引）で 0 行を返した（原因は未確認。WETH の Transfer のログで代えた）。
- 全部のテスト（回の始めに流した。変更前の main）：**1 failed**・5594 passed・2 skipped（exit 1、約 16 分）。落ちたのは tests/test_fb_keeper_ripcord.py::test_closed_without_take（earner-pc が名札を置いている単位。この回は notes しか変えていないので触っていない）。

## 追記（16:36）：まとめの後に見たもの
- BTCD の窓口のもう一方の呼び手（0x9b6f014b… 経由の 89 件）は、BTCD の側の運用の契約が Morpho Blue から担保を引き出して現金にする操作だった（自分の資金＝まねない）。
- そこから **Morpho Blue（Ethereum）の 2 市場**が出た（番号も担保もノート・bots に無かった）：0xc89db30f2cf64a953e99eff269246cb5454e7b023ca21db2edfa69abac08c988（WBTC を借りる。借金 17.75 WBTC）と 0x40214ed9806ea22527049b7d2f0398d140a0793f72b9b4ac674e5527a1044963（USDC を借りる。借金 65,272.75 USDC）。担保は Wrapped sBTCD、LLTV 77%、借り手は各 1 者、HF 1.544・1.536。20 日ぶん 13 点で HF は 1.532〜1.546（係が戻している）＝**保留（作らない）**。notes/ledger/ethereum-0xc89db30f.md。
- 作り手へ：Morpho の清算の単位が市場を番号で持つ形なら、この 2 つは「割れるのは係が止まった時だけ・借金は大きい」市場。足す前に、名簿に無い番地が包みを受け取れるかを確かめる（未確認）。
