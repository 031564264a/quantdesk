# 調査役（scout-fable-pc）の回のまとめ 2026-12-25 10:23〜10:46 JST

## 仕分けた件数
- 流し見の続き：**8,303 件**（2,898 組・35 チェーン。12-25 09:18 より後の分、--claim scout-fable-pc。ledger/batch-20261225-1025-hits-fable）。深掘り候補 3 組（base 0x820d21ca→0x16bb23fd、bsc 0xe16d0a8a→0x6ff6ae72、robinhood 0xaabf9ec3→0x6f84efd1）と、前の回の未確認 3 組の受領書を公開ノードで読み、**6 組とも片道の両替・在庫の売り買い＝まねない**。bsc 0x81f388cb…（0x69ff110f…）は 2 回目も not_found＝未確認。
- research の単位：**132 本**（結果に取引なし 80 本）。拾った取引 366 件のうち新しい 47 件（7 チェーン、依頼 scout-fable-20261225-1026-research-*。10:26 に出して 10:38 には答えがあった）→ 32 組：深掘り候補 1（ethereum 0x4c521367→CoW の決済の契約＝許可された solver＝まねない）、値段待ち 17、まねない 14。linea の清算の 2 契約（0x8bc0399d・0xbde7c585）は 12-03 の値下がりの日の証拠で、ノートも単位（fb_liq_aave3_linea）ももうある（ledger/batch-20261225-1040-research-fable）。
- tx_skim の earners 300 行：送り主・呼び出し先のどちらもノートに無い行は **0**。markets.json で slow_catchable_net_usd が 1 ドルを超える 2 市場（optimism の Moonwell＝単位あり、arbitrum 0x3ff516b8＝12-24 に「現金なし・取れない」と判定済み）も新しいもの無し。
- 累計：流し見の当たりは前の回の 940,440 件＋この回の 8,303 件。

## 深掘り（清算でないもの・古い場所）
| 相手 | チェーン | 手口 | 測った数字 | だれでも呼べるか・元手 | 判定 |
|---|---|---|---|---|---|
| Sky の LitePSM 0xf6e72Db5… と Uniswap V3 の DAI／USDC 0.01% 0x5777d92f… | ethereum | 手数料 0 の 1:1 の窓口と DEX の差 | tin・tout とも 0。14 日・43 点の tick は −276,326〜−276,324（1:1 は −276,324.0）＝差は 2 bp 以内、プールの手数料 1 bp | 呼べる・借りて 1 取引 | 取れない（protocols/ethereum-sky-litepsm） |
| dYdX の SoloMargin 0x1E0447b1…（ノートに無かった） | ethereum | 古い信用取引に残った借り手の清算 | 預かり 約 487 万ドル（WETH 1,598・USDC 83.2 万・DAI 153.3 万）、借金は合計 約 325 ドル（0.0138 WETH・114.9 USDC・188.3 DAI）。WETH の値段の係が 889.99（Chainlink は 1,563.39）で止まっている。全市場 closing | 呼べる | 取れない・触らない（借金が小さい。止まった係に乗る形。protocols/ethereum-dydx-solo-margin） |
| crvUSD の発行市場の線のそばの借り手（05:16 のノートの読み直し） | ethereum | 清算（Controller.liquidate） | 3 人とも動かず（health 0.1327%・1.2641%・1.7106%）。借金 5 万以上・health 6% 未満はほかに 3 口（0xa8e9fdc7… の WBTC 3.04%・208 万と tBTC 3.21%・195 万、0x7684e0c3… 5.13%・26 万）＝合わせて 6 口・約 525 万 crvUSD | 呼べる・借りて 1 取引 | 保留のまま（割れるのは値下がりの時。earners/2026-12-25-ethereum-crvusd-mint-near-zero-health に追記） |

## 名前で探した分（読む前に notes を 1 回読んで引いた）
約 330 個の名前・関数名を notes・bots の全文（3,150 万字）と突き合わせた。出てこない／少ないもののうち、呼んだ人に報酬が出る・だれでも清算できる形で読む価値があるものを 1 つずつ確かめると、どれも結論がもうあった：Curve の FeeCollector・Reserve の DutchTrade と Folio・Sky の bark と競売・Olympus の Heart・Morpho の PreLiquidation・Unit Protocol・Aave V1・Compound V1・Alpaca・Squeeth。新しく読んだのは SoloMargin だけ。**名前から探す道はほぼ尽きている。**

## DefiLlama の調査（llama_survey）
- index.json：chains_done_this_round 610／613、tvl_share_done 1.0、protocol_rows 19,038、protocols_with_candidates 171。
- 候補つきの行で、送り主も呼び出し先もノートに無いもの：**0**（tools/scout_batch_llama_unseen.py --with-candidates）。
- 名前がノートに無い行（18 分類・TVL 30 万ドル以上の上位 500）：EVM でない・理由なし 267、adapter_unreadable 86、no_contract_on_chain 70、no_address 37、no_logs 15、no_module 10、only_shared_tokens 8、no_candidate 5、rpc_error 2。EVM の上位は Hyperliquid の注文板・Lista の預かり・mETH・cbETH・GMX（名前違いで既読）・Lighter・Alchemix V2・Alpaca（判定済み）などで、だれでも呼べる報酬の形は見当たらない（名前と分類だけで見た。契約は読んでいない）。
- この回に自分で番地を足して読んだプロトコル 2 つ：Sky の LitePSM（取れない）、dYdX の SoloMargin（取れない・触らない）。

## 次に作る上位（前の回から変わらない。この回の新しい候補は 0 件）
1. Ethereum の crvUSD の発行市場の清算：見張るのは上の 6 口。入口は各 Controller の liquidate(user, min_x)、開いた印は health(user, true) < 0。1 取引で取り消せる・単位なし・担保（sfrxETH・WBTC・tBTC・cbBTC）は Curve／Uniswap で売れる（売り場の深さは未確認）。取り合いは作り手への支払いの競りになる見込み（証拠：0x279ad3c7… は 6.556 ETH のうち 6.30 ETH を作り手に払った）。
2. Ethereum の LlamaLend の線に近い借り手（protocols/llamalend-20261225-0509-factory-state-fable）。
3. rsk の Sovryn の清算（再開待ち・約 200 ドル）。
台帳に足すべき署名：この回は無し。

## 未確認・自分の誤り
- ノートの時刻を 1〜3 分先に書いた所を 2 つ直した（LitePSM のノート・流し見の追記）。
- 最初の 2 回の push（ノートと依頼だけ）は、全テストを待たずに出した。
- bsc 0x81f388cb… の受領書、SoloMargin の借り手の一覧は読んでいない。crvUSD の足した 3 口の帯は 10:49 に読んだ（3 口とも柔らかい清算の途中。earners のノートの追記）。
