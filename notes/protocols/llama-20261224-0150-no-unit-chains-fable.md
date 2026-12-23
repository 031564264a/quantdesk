# 調査の表：単位が無いチェーンの貸し借りを TVL の順に見る（2026-12-24 01:50 JST、scout-fable-pc）

仮説：調査の表（status/llama_survey）の候補（earner_candidates）は全員ノートにある（351 行、未見の送り主 0）。残っているのは「チェーンごと単位が無い」所ではないか。
測り方：チェーンごとに Lending・CDP の TVL を足し、bots の fb_・liq_ の単位が見ているチェーンと突き合わせる（387 チェーン、10 秒）。上から、契約の番地がノートに無いものを公開ノードで読んだ。

| チェーン | プロトコル（調査の表の TVL） | 読んだ番地 | 測った結果 | 判定 |
|---|---|---|---|---|
| monad | Euler V2（1.26 億ドル、rpc_error） | 工場 0xba4dd672062de8feedb665dd4410658864483f1e、金庫 178 | 借金 約 1,670 万ドル。12-05 に 2 件・窓 0.3〜0.7 秒・8,200 USDC で残り約 2.8 ドル | 取り手あり・保留（protocols/monad-euler-v2） |
| tempo-presto | Morpho Blue（親の行で 5,690 万ドル、no_logs） | 0x10ee9aac980a180dd4dcfc96c746d60b0ea88f97（できたのはブロック 2,146,433〜2,146,437） | 直近 160,000 ブロック（1 ブロック 0.54 秒＝約 24 時間、16 区間のうち 12 が読めた）でイベントは利息の 3 本だけ。動いた市場は 1 つ（pathUSD 借入・cbBTC 担保・LLTV 77%・借金 9,087） | 取れない（借り手がほぼ居ない） |
| tempo-presto | Morpho Midnight（同上） | 0x31ff800b0fa4aa42071d4ae9d0392e84f256d83d | 直近 160,000 ブロックのうち読めた 10 区間でイベント 0 本 | 取れない（動きなし）。6 区間は未確認 |
| citrea | Morpho Blue（614 万ドル）・Mystic Finance Lending（503 万ドル） | 番地を絞らず Aave 型の LiquidationCall と Morpho の Liquidate の印 | 直近 20,000 ブロック（1 ブロック 2.0 秒＝約 11 時間、20 区間とも読めた）で 0 件 | 取れない（静かな日は 0 件。値下がりの日は未確認） |
| megaeth | Aave V3（466 万ドル）・Morpho Blue（52 万ドル） | Morpho 0x18120312a7cf44dcfec6dce5632a431579ed9100 | Morpho は直近 120,000 ブロックでイベント 0 本。清算の印の読みは 20 区間のうち 18 が時間切れ | 未確認 |
| ink | Tydro（6.38 億ドル、adapter_unreadable） | プール 0x2816cf15f6d2a220e789aa011d5ee4eb6c47feba | 台帳では清算 540 件・7 日 17 件・取り手 6 者 | 既にある（live/bots/liq_flash_l2/targets.json・liq_paper_aave） |
| stable・pharos・plasma | Morpho Blue・Aave V3 | — | この回は読んでいない（coverage_axes の 12-23 21:30 の行に前の結果） | — |

## 候補のある行で、名前がノートに無かったもの（5 行）
| チェーン | プロトコル | 誰が・どの関数で | 判定 |
|---|---|---|---|
| arbitrum・ethereum | ufarm-digital-v2 | 0xe350f871…・0x4dbeb0b5… が Uniswap v3 の NFT 管理（0xc36442b4…）の multicall・collect（0xfc6f7865） | 取れない（自分の LP の手数料の受け取り） |
| pls | powercity-earn-protocol | 0x19e42891… が 0xd92df13b… の 0x2e17de78（unstake） | 取れない（利用者の引き出し） |
| robinhood | stonkbrokers-safety-deposit-box・smart-lp | 0x2b247f27… が 0x73991a25… の collect | 取れない（自分の LP） |

## 候補の無い行の理由（全 38,812 行）
adapter_unreadable 8,605、no_module 7,616、no_logs 7,501、理由なし 4,907、no_contract_on_chain 2,346、chain_unreachable 1,822、not_evm 1,795、no_address 1,143。index.json：chains_done_this_round 384／surveyable 376、tvl_share_done 1.0、protocols_with_candidates 171。

結論：単位の無いチェーンで借金が大きいのは Monad だけ（Euler 約 1,670 万・Morpho・Aave 型・Curvance）。Tempo・Citrea・MegaETH は TVL の数字ほど借り手が居ない。
