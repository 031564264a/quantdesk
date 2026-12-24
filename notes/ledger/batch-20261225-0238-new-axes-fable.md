# 新しい軸 4 つの読み（2026-12-25 02:10〜02:38 JST、scout-fable-pc）

名前の突き合わせ（仕組みの名前 約 430 個を 1 回の読みで数え、notes に 0〜2 回しか出ないもの）から、元手なし・1 取引で閉じる形のものを 4 つ選んで、状態と直近の印を公開ノードで読んだ。**すぐ作れる候補は 0。**

| チェーン | 相手・契約 | 何か | 測った数字 | 判定 |
|---|---|---|---|---|
| ethereum | Origin の Lido ARM 0x85B78AcA6Deae198fBF201c82DAF6Ca21942acc6 | stETH を定価（0.9985 WETH）で買う窓口。DEX で安く買って売り込めば元手なしで閉じる | 資産 1,512.8 ETH・WETH 215.37 のうち両替に使えるのは 約 45。Curve との差は今 −6〜−13bp。12-04 は +3〜+15bp が 400 ブロック以上続いたが、使える額が 0 で売り込めず、111 WETH が足されると 260 ブロックで空（最後の 93 は 7 ブロック、CoW の精算と 0x8f10b468…）。直近 2.5 日の持ち込み 16 件・最大 0.045 stETH | **まねない**（02:44 の答え：30 日で 706 件・7,857 stETH、うち直近 14 日は 18.3 stETH。大きい持ち込みは solver が利用者の売り注文を流したもの。差がある時はお金が無く、お金がある時は速さ勝負。30 日分は依頼 0218・0221 の答え待ち。earners/2026-12-25-ethereum-origin-lido-arm） |
| ethereum | Set Protocol の AuctionRebalanceModuleV1 0x59D55D53a715b3B4581c52098BCb4075C2941DBa（Index Coop の指数の組み替え。値段が時間で動き、だれでも bid） | 時間で値段が動く競売 | コードあり。直近 80,000 ブロック（約 11 日）を 1,000 ずつ 80 区間に分け、読めた **52 区間（約 7.2 日分。直近の 20 区間は全部）で印 0 件**（空は 2 つのノードで確かめた。残り 28 区間は時間切れで未確認） | **まねない**（02:44 の答え：60 日分 87 区間のうち読めた 85 区間で印 **0 件**＝止まっている。2 区間は提供元が古いブロックを断った） |
| base | Seamless の LeverageManager 0x38Ba21C6Bf31dF1b1798FCEd07B4e9b07C5ec3a8（レバレッジ・トークンの組み替えを、時間で値段の下がる競売で外の人に任せる） | 組み替えの競売 | 工場 0xe0b2e40e… の numProxies()＝**1**。直近 468,000 ブロック（約 1.08 日。Base は 1 ブロック 約 0.2 秒）の印 **0 件**（12 区間とも読めた） | **まねない見込み**（1 本だけ・動きなし。14 日分は依頼 0228 の答え待ち） |
| ethereum | 同じ Seamless の LeverageManager 0x5C37EB148D4a261ACD101e2B997A0F163Fb3E351 | 同上 | 工場 0x603da735… の numProxies()＝**10**。直近 14,000 ブロック（約 2 日。26 区間のうち読めた 14）の印 **1 件**（0x67f08742…、ブロック 26,700,771、印 0x1ece35fa…＝名前は未確認、組み替えの印 0x111d3eba… ではない） | **保留**（30 日分は依頼 0229 の答え待ち） |
| ethereum | Usual の USD0++ 0x35D8949372D46B7a3D5A56006AE77B215fc69bC0 の下限値での払い戻し | 定価の窓口（USD0++ → USD0 を下限値で） | getFloorPrice()＝**0.92**、発行 4.79 億枚、paused＝false。Curve の USD0/USD0++ プール 0x1d08E7ad…（残高 38,370 USD0・229,713 USD0++）で 1,000 USD0 → 1,022.3 USD0++（＝1 枚 0.978 USD0）、10 万 USD0 → 100,508 枚 | **まねない**（市場 0.978 ＞ 下限 0.92。買って払い戻すと 6% の損。市場が 0.92 を割った時だけの機会で、今は遠い） |

## 名前の突き合わせで「読まない」と決めたもの（理由だけ。RPC では読んでいない＝未確認）
- 呼んだ人への報酬が無い公開の入口（作りを覚えている範囲。契約は読んでいない）：Sky の Vow.flap・Livepeer の initializeRound・Ampleforth の rebase・Centrifuge の closeEpoch・The Graph の古い割り当ての片付け・OP 系の FeeVault.withdraw・Rocket Pool の distributeBalance・Frax の depositEther・Drips の split。
- 許可制と覚えているもの：Balancer v3 の手数料の掃き出し・Sushi の WethMaker・Arrakis・Tokemak の LiquidationRow・DeFi Saver・Summer.fi の自動化。
- もうノートに結論があったもの（読み直していない）：Curve の FeeCollector・PegKeeper、Olympus の Cooler と Heart、Reserve の DutchTrade・Folio、Carbon の Vortex、Chainlink の手数料の競売（12-25 01:48 scout-pc、最多の 1 者で 14 日 約 7 ドル）、Stake DAO・Concentrator・Llama Airforce の harvest、Pirex（buffer＝0）。

## 道具と依頼の不具合
- requests/rpc/builder-fable-pc-20261225-0150-hypurrfi-liqs.json・-borrows.json は文字コードが cp932 で、サーバーは liqs を「json: 'utf-8' codec can't decode byte 0x82」と断って済みにしていた（status/rpc_answers/builder-fable-pc-20261225-0150-hypurrfi-liqs.json）。同じ中身を UTF-8 で scout-fable-pc-20261225-0215-hypurrfi-liqs-utf8・-borrows-utf8 として出し直した（96 calls・1,096 calls）。**作り手へ：fb_liq_hypurrfi_hyperevm のまねる相手の答えは、この 2 つの id に出る。依頼のファイルは `encoding="utf-8"` で書く。**
- tools/scout_batch_research.py は、その 2 本を読んだ所で UnicodeDecodeError で落ちた。読めない文字を置き換えて読むように直した（前：落ちて 0 件、後：新しい取引 21 件を拾えた）。
