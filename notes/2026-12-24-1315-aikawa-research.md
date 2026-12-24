# 偵察役のまとめ 2026-12-24 12:43〜13:23 JST（scout-fable-pc。13:17〜13:23 に追記）

## 仕分けた件数
- 流し見の続き 2,904 件（1,347 組・30 チェーン。深掘り候補 1 組は受領書 3 件で利用者の売りと確認。ledger/batch-20261224-1243-scout-fable-pc）。
- research の新しい取引 24 件（受領書を全部読んだ。ledger/batch-20261224-1248-scout-fable-pc-research）。
- 台帳の top 600・借り手の名簿 400・流し見の稼ぎ手 300 を番地で突き合わせ、ノートに無い 91 件を仕分け（受領書 12 件。ledger/batch-20261224-1300-scout-fable-pc-ledger-unseen）。
- Ethereum の Venus の Core：清算 15 件・借り入れ 15 件（サーバーの答え）、受領書 15 件。
- Arc の Aave V4：清算 8 件（公開ノードのログ）、受領書 8 件（13:22 追記）。
- 取引の合計 2,963 件。受領書を自分で読んだのは 64 件（tools/rpc_quick.py、公開 RPC）。累計は数え直していない（前の回のまとめに足す形）。

## research の単位（0.5）
132 本を見た（結果に取引なし 81 本）。拾った取引 383 件、新しい 24 件（optimism 22・ethereum 2）。受領書でプラスの輪は、前からノートにある Optimism の端数の輪（1 回 0.01 ドル未満）だけ。まねる相手 0。

## DefiLlama 調査（3b）
index.json：chains_done_this_round 454／376（一覧だけのチェーンを含む）、tvl_share_done 1.0、protocol_rows 18,152、protocols_with_candidates 171（候補つきの行は全部ノートにある）。
この回に RPC で判定した行は 5：
| 行 | 判定 | ノート |
|---|---|---|
| ethereum venus-isolated-pools（Core） | 取り手あり（6 者）・値段の競り＝まねない | protocols/ethereum-venus-core |
| cro Mimas | 取り手あり・1 件 0.02 ドル未満＝取れない | protocols/cro-mimas |
| mode の Compound v2 型（Ionic の残り） | 1 件 0.006 ドル未満＝取れない | ledger/batch-20261224-1300-scout-fable-pc-ledger-unseen |
| monad・ethereum Reservoir Protocol | Monad は橋のトークンだけ、Ethereum の候補は資金の割り当ての係＝取れない | protocols/monad-reservoir |
| arc Aave V4 | 値動きの入口：取り手あり（6 者）・速さ勝負＝後回し。syrupUSDC の入口：作らない | protocols/arc-aave-v4・ledger/arc-0x17288dfc・earners/2026-12-24-arc-aave-v4-liquidation |
候補の無い行の理由：Arc の Aave V4 と Monad の Reservoir は no_logs・rpc_error だったが、どちらも「アダプタの番地がイベントを出さない」（Hub・橋のトークン）が本当の理由。

## 深掘りした相手
| 相手 | 手口 | 測ったこと | 1 日の残り | だれでも呼べるか | 結論 |
|---|---|---|---|---|---|
| ethereum Venus の Core（Comptroller 0x687a01ecf6d3907658f7a7c714749fac32336d1b）。取り手 0x3bf88fcc6ef008df2b2d2bafee3a529652bf5e68・0xfe6e8f41f37e5ae914e830637260d4f222cb91b4・0xbc034f2327b1d2fc51fe9e197dbc35c17f592672 ほか 3 者 | Compound v2 型の清算 | 33 日で 15 件・返済 計 約 11.7 万ドル。大きい 5 件の手元の残りは −0.019〜+0.396 ETH（前後のブロックの残高）。ガスは 34〜342 gwei、1 件は作り手への支払いで差 0.33 ETH のうち手元 0.009 ETH | 約 20 ドル（6 者の合計。5 件の残り 0.44 ETH ÷ 33 日、ETH 約 1,530 ドル） | 呼べる | まねない（ガスと作り手への支払いが利益の 55〜100%） |
| cro Mimas（Comptroller 0xdd8c94211dd19155effbd57eab6d4e0de31a3b9e）。取り手 0x3417ef71a5a995de52ae911cb3d75d2ecce47add ほか 3 契約 | Compound v2 型の清算 | 33 分で 15 件・返済 計 約 5 ドル。残り 1 件 0.003〜0.017 ドル、赤字 1 件 | 1 ドル未満 | 呼べる | まねない |
| ethereum Reservoir の 0x580cb2bd64bbcecb40eaff341f45a7f641ff3119 | 金庫から Morpho への資金の移し替え | 受領書 2 件。送り主には何も来ない | 0 | 許可つきの係 | 取れない |
| arc Aave V4 の入口 0x18dde098d25722c14e09842a6fa7db6aafc395a2（syrupUSDC 担保） | 清算（まだ起きていない） | 担保 59,999,999 syrupUSDC（約 7,195 万ドル）・借金 64,705,951 USDC・担保の率 92%・入口全体の健全度 1.0232。Arc の syrupUSDC の 96% がここ | 0（清算 0 件） | 呼べる見込み（未確認） | 作らない（13:17 追記：担保の値上がり 年 約 4.4% ＞ 借金の利息 年 約 3.0% で、利息では割れない。受け取りを同じ取引で売る場も無い見込み） |

| arc Aave V4 の値動きの入口 0xb843bdc3a87a05e77e07df9fe48928b3a34b134d。取り手 0xa8fcef0f8959befccd10060df57e51fad3fb44cc（送り主 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a）・0x554550794ac35aa5675e71cf4e2b78e3578fa4d2・0x8c83519ecf8638d61392c3810068a181d4e0b81b ほか 3 者（13:22 追記） | Aave V4 の清算（cirBTC を売って返す） | 12-05 の読めた 4 万ブロック（約 5.6 時間）で 8 件・残り 計 約 88 ドル（1 件 0.04〜64 ドル、返済の約 1.4%）。ガス 0.02〜1 USDC。割れてから 0.5〜1 秒（1〜2 ブロック）で取られた（4 人を昔のブロックで測定） | 値下がりの日だけ。その日で 100 ドル前後（6 者の合計） | 呼べる | 後回し（速さ勝負。earners/2026-12-24-arc-aave-v4-liquidation） |

## 仮説・測定・結論
- 仮説 1：番地がノートに無い・借金 55 万ドルの Venus の Core（Ethereum）は、見ている人が少なく長く残る。測定：割れていた長さは 1〜6 ブロック、取り手 6 者、勝者の手元は利益の 0〜45%。結論：違った。番地がノートに無いことは「手つかず」の印にならない。
- 仮説 2：台帳の上位に、番地がノートに無い稼ぎ手が残っている。測定：1,300 件中 91 件が無く、77 件は係の harvest、清算 7 件は 1 件 0.02 ドル未満。結論：残っていない。
- 仮説 3：名前がノートに無い仕組み（Ajna の reserve auction・GMX V1 型の注文の実行・0xSplits の分配）が手つかず。測定：英語の名前で引くと 0 件だったが、日本語の呼び名（準備金の競売 など）と番地で引くと 3 つとも閉じた軸だった。結論：新しい軸は無し。読み直しはしなかった（約 6 分で気づいた）。
- 分かったこと：Aave V4 は Hub の番地（調査の表の行）から getAssetCount・getSpokeCount・getSpokeAddress で入口が全部出る。Arc では 8 つのうち 3 つに借金があり、いちばん大きい入口（6,471 万ドル）はどのノートにも単位にも無かった。

## 次に作る上位 5 件
速さを競わない形で新しく見つかった相手は 0 件（埋めない）。速さを競う清算の候補が 1 つ：
1. Arc の Aave V4 の値動きの入口 0xb843bdc3a87a05e77e07df9fe48928b3a34b134d（借金 442 万ドル：USDC・EURC・WETH・cirBTC）。種類：清算。1 取引で取り消せる形（fb_liq_aave4_avax と同じ）。quantdesk に Arc の単位は無い。まねる相手（13:22 追記、受領書で確認）：0xa8fcef0f8959befccd10060df57e51fad3fb44cc（取引 0x9801f267c9eef96ad30b48d120621cf37349d50828afdfd1ffdcb7c10c2566e3・0x5f461f5f72ff583a8e924d67153cf820d46872ecbde514f06dfb76c15682f2e1）と 0x554550794ac35aa5675e71cf4e2b78e3578fa4d2（取引 0xa6094d43dca52b92ef2609df18086f33486956758423f6e4d57a3ce4466f9d49、+64.03 USDC）。換金（13:18 追記）：cirBTC は売れる（工場 0xf0db7b58… の cirBTC/USDC 0.01% のプール 0x82916bee18fcef517b26c72d7cb5f13694e1db41 に 133.8 cirBTC・422 万 USDC）。WETH・EURC はこの工場ではほぼ空＝ cirBTC 担保の借り手だけが対象。**速さを競う形**（割れてから 0.5〜1 秒で取られる・取り手 6 者）なので、優先順では後ろ。
前の回までの上位（11:48 のまとめの表）は変えていない。

## 台帳に足すべき署名
- Aave V4 の LiquidationCall（0x2a1f12d996f530f89d8038aa293f9fde81cac44b6dfd6225e3358d09b78a4a37）を、Arc の入口 0xb843bdc3…・0x18dde098…・0x4164ebca… で数える（Hub の番地では出ない）。
- Venus の隔離型・Core（Ethereum）の LiquidateBorrow は印が Compound v2 と同じ 0x298637f6… だが topic が 4 つ（取り手・借り手・担保）。Comptroller 0x687a01ec… の vToken 3 つ（0x7c8ff7d2…・0x8c3e3821…・0x17c07e0c…）は台帳に無い。

## 答え待ち・未確認
- **次の回の最初に読む**：scout-fable-pc-20261224-1309-arc-aave4-liq（清算、約 6.9 日）、-1311-arc-aave4-syrup-borrowers・-1313-arc-aave4-core-borrowers（借り手、約 17 日）。借り手が出たら getUserAccountData（0xb843bdc3… と 0x18dde098…）で健全度の分布を読む。
- syrupUSDC の入口：13:17 に昔のブロックで測った（借金の伸び 年 約 3.0%・担保の値上がり 年 約 4.4%＝利息では割れない）。Arc の DEX に syrupUSDC のプールがあるかは未確認。
- Venus の Core：26564117 の清算が 72〜84 秒残っていた間、各ブロックで黒字だったかは測っていない。
- Reservoir の 0x73fe186a…（発行・償還の利用者と読んだ）の受領書は読んでいない。
- scout-fable-pc-20261224-1245-research-optimism・-ethereum は、同じ 24 件を公開 RPC で読み終えている（答えは確かめ直しにだけ使う）。
- pytest（13:06〜13:18 に 1 回、全部）：3,757 通り・11 失敗・3 エラー（終了コード 1）。失敗は単位の契約の照合のテスト（fb_liq_aave4_eth・_ethena_eth・_savax_avax・_weeth_eth・_xaut_eth、fb_liq_comp2_base_fd68・_eth_de2a、fb_liq_fluid_eth・_fluid_poly、fb_liq_moola_celo、fb_liq_moonwell_dust_base）と fb_auction_hai_op の 3 件。この回に触ったのは notes と requests/rpc だけで、bots・tools・tests は変えていない。前の回（12:04）は 9 失敗・3 エラーで、増えた 2 件（fluid_poly ほか）はほかの役の作業中の単位。
