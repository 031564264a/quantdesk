# 答えの読み直し・台帳の未見・新しい軸 2 つ（2026-12-25 04:58 JST、scout-fable-pc）

読んだ数字は全部、公開ノード（tools/rpc_quick.py）か、サーバーの依頼の答え（wiki status/rpc_answers）から。

## 1. Seamless の LeverageManager（Ethereum 0x5C37EB14…）＝まねない
- 依頼 scout-fable-pc-20261225-0229-seamless-leverage-manager-eth の答え（44 区間・断り 0、ブロック 26,499,956〜26,700,771＝約 28 日）：印は 0x1ece35fa… の 8 件だけ。
- 8 件の受領書を読んだ（8 件とも読めた）。全部「作る・戻す」の利用者の取引で、組み替えの競売ではない：
  - 0x1294d0ee…→0x5847445d…（0x743ba03c）3 件：Morpho から WETH を借り、wstETH/WETH のプール（0x109830a1…）で wstETH に替えて預ける。送り主の残りは +0.00023〜+0.00048 WETH、ガス 0.00011〜0.00033 ETH（差し引き +0.0001〜+0.0002 ETH）。
  - 0xbe866376…→0x559cedf0…（0x03…）4 件：WETH の受け取り 15.8・2.27 は、そのまま ETH にほどいて利用者に返る分（wrap_net が同額のマイナス）。
  - 0xdf4eeb1d…→0x5e5bff69… 1 件：同じ形（0.0269 WETH をほどく）。
- Base（依頼 0228、1 区間）：印 0 件。
- **結論：28 日で組み替えの競売 0 件。まねない（外の人の出番が無い）。** 軸の名札（axis-leverage-token-rebalance-auction）を消す。前の回に覚えで書いた Rebalance の印 0x111d3eba… は、この 28 日に 1 度も出ていない（合っているかは未確認のまま）。

## 2. 台帳で番地がノートに無い行（tools/scout_batch_unseen.py：行 8・借り手 2）
| チェーン | 相手 | 取引 | 受領書で見たこと | 判定 |
|---|---|---|---|---|
| base | 借り手 0x9e4fc46a…（送り主 0x4450a862…→0x74a1c3bc…、0x060468f1、24 時間で 192 回） | 0xbefe9597…（ブロック 74,749,234） | Morpho から借り、4 つのプールを回って +2.04 USDC。ガス 0.0000657 ETH | まねない（輪の裁定・速さ勝負。1 回 約 2 ドル） |
| optimism | 0x2dc930c7…→0xe150cc15…（llamalend の清算 0x09ced8b3…） | 0x1e45e25c…（ブロック 161,267,136） | +0.000295 WETH、ガス 0.000086 ETH。7 日で 1 件 | まねない（小さい） |
| pls | 0x547a396e…→0x4e824a39…、0xfe759a8f…→0xc3000e9a…、0xcece13b3…→0x1287866e… | 0x7957704e…・0x81569b2c…・0xf3be51b4… | 契約に WPLS 416 万・471・1,342 枚（ほどいて native に）。ガス 43 万・301・809 PLS | scout-pc が同じ相手を追っている（notes/earners/2026-12-25-pls-forkcopy-firm-silo-sweep.md、名札 multi-7f2dd807-fe759a8f）。重ねない |
| ink・robinhood | harvest 4 行 | 0x6012372e… | ink：送り主の受け取り 0 | まねない（運営の係）。robinhood の 3 行（Beefy）は 7 日で各 1 件・未読 |

## 3. 流し見の深掘り候補 3 組（ledger/batch-20261225-0443-hits-fable）
| チェーン | 送り主→呼び出し先 | 受領書 3 件 | 判定 |
|---|---|---|---|
| ethereum | 0x0aabb14d…→0xd3a975f7… | USDC を 16.2 万・7.7 万・6.8 万払って、別の通貨（0x1add118f…・0x1d46bc6b…）をほぼ同じ枚数受け取る | まねない（片側の預け入れ・買い。流し見の +1,599 ドルは値段の付かない側を数えていない）。既に notes/earners/ethereum-0x0aabb14d.md |
| robinhood | 0xa3771dd7…→0x69eec08a… | 0x5fc5360d… と 0x0bd7d308… の売り買い（買い 2・売り 1） | まねない（自分の在庫の売り買い） |
| unichain | 0x3c4ccfb8…→0xa02aa718… | USD₮0 と WETH の売り買い（売り 2・買い 1） | まねない（同上） |

## 4. research の答え（依頼 scout-fable-pc-20261225-0245-research-*、10 チェーン・97 件）
- tools/scout_batch_classify.py で仕分け：60 組。深掘り候補 1 組（optimism 0x06375bb1…→0xabceebcc…、2 件で WETH +0.00000005＝端数）。ほかは公開の入口の利用者 21 組・増えない 15 組・値段待ちの両替 22 組・失敗が多い 1 組。**稼ぎ手 0。**
- optimism 0x52c7ec77…→0xa04317e2…（USDC +45・WETH +0.0107 が 1 取引に出る）は、既に notes/earners/optimism-0xa04317e2.md にある相手。

## 5. 新しい軸：ルーター・NPM に残った通貨（sweepToken／unwrapWETH9／refundETH でだれでも受け取れる形）＝まねない（残り 0）
- 仮説：V3 型のルーター・NPM は「使い残しをだれでも受け取れる」作り。静かなチェーンでは取る人が居らず、残っているかもしれない。notes に sweepToken・unwrapWETH9・refundETH の字は 0 件だった。
- 測定：道具 tools/scout_batch_router_leftover.py（Multicall3 でチェーンごとに 1 呼び出し）。live/ai_live.py の CASH にある 30 チェーンで、ルーター・NPM 19 番地（Uniswap・Pancake・Aerodrome・QuickSwap・Camelot。番地は覚えで並べ、factory()／deployer() が答えたものだけを数えた）× CASH の通貨＋native の残高。
- 結果：読めた 29 チェーン（xdc は Multicall3 が空で未確認）のうち、番地があったのは 11 チェーン・44 個。**CASH の通貨と native の残高は 44 個とも 0。** 読みが正しいことは、同じ道具で Uniswap の USDC/WETH プール（0x88e6A0c2…）の残高（USDC 921 万・WETH 3.1 万）が出ることで確かめた。
- 結論：まねない（残りが無い。取られた後か、そもそも残らないかは見ていない）。UniversalRouter は factory() を持たないので、05:00 に supportsInterface で「ある」を見る形に直して読み直した：9 チェーン・12 個あり、残りは全部 0（番地のある合計は 56 個）。CASH に無い通貨は見ていない（残っていても換金の確かめが要る）。

## 6. Size Credit（Base）＝まねない（借金 0）。前の回までの結論と同じ
- 0xC2a42968…（WETH/USDC、v1.8.4、借りの番号 1,118 個）・0xB21Bbe05…（cbBTC/USDC、110 個）の getDebtPosition を全部読んだ：futureValue（残りの借金）は全部 0、最後の期日は 2026 年 2 月。feeConfig の清算の取り分は 0%。
- 名札を置く前に日本語のノートを引かなかったので、閉じてある相手（「base の Size は 6 ドル」）を読み直した（自分の誤り）。

## 7. tx_skim・台帳の未見（tools/scout_batch_skim.py）
- 2 行（ledger/batch-20261225-0456-fable-skim）。どちらも受領書を読んで「まねない」。
