---
type: result
title: Dune の公開ダッシュボード（1inch の清算者の損益）を読んだ：使える集計の場所と、市場の表に無かった Robinhood の Morpho
date: 2026-12-24
---
オーナー指示（12-24）「なんで dune.com/search を使わないの？」「これもやって」。Dune の接続は読み取り専用（新しい集計は実行できない）だが、公開のダッシュボードの検索と、保存済みの結果の読み取りはできる。

# 仮説
受領書を 1 件ずつ読まなくても、清算の勝者と利益は公開の集計にある。

# 測定（読んだ値。保存済みの結果なので古さに注意）
## 使える場所（1inch、4 時間ごとに元の表を更新。清算者ごとの量・上乗せ・ガス・作り手への払い・損益、全チェーン）
- Aave：https://dune.com/1inch/aave-liquidators （集計 8899108）
- Morpho：https://dune.com/1inch/morpho-liquidators （集計 8896507）
- Compound・Spark：https://dune.com/1inch/compound-liquidators ・https://dune.com/1inch/spark-liquidators （未読）
- Morpho 公式：https://dune.com/morpho/morpho-liquidation （清算者の成績・不良債権。未読）
- 探し方：ダッシュボードの名前の検索は動く。集計の名前の検索は 1 回エラーだった。

## Aave（2026-01-01〜12-21、保存 12-23、清算者ごと）
| | 値 |
|---|---|
| 清算 | 109,950 件・返済 17.4 億ドル・清算者 2,626 |
| 上乗せ（オラクルの値段） | 9,770 万ドル |
| 作り手への払い | 3,485 万ドル（上乗せの 35.7%。Ethereum だけ） |
| ガス | 209 万ドル |
| 損益（売る前・フラッシュの手数料の前） | 6,086 万ドル |
- 上位 1 者（0x22330d95…）が量の 22%。払いの割合は上位で 30〜50%。清算の中央値は 61 ドル。
- **注意**：この損益は L2 の払いを 0 と置く（Chainlink の競りの入札は入っていない）。Base の Morpho では入札が上乗せの 81% だった（notes/2026-12-24-1205-why-no-profit-svr.md）ので、L2 の値は上限。
- うちの前の測定「Ethereum は 67〜99% が払い」より小さい（35.7%）。前の測定は件数が少なく、期間も違う。Ethereum の見込みは見直す余地がある（未確認）。

## Morpho（2026-09-01〜10-04 の 34 日、保存 10-05＝古い、チェーンごと）
| チェーン | 清算 | 清算者 | 差（担保 − 返済） | ガス | 中央値 |
|---|---|---|---|---|---|
| base | 923 | 86 | 181,674 | 5,446 | 36 ドル |
| **robinhood** | 362 | 87 | **81,936** | 80 | 175 ドル |
| ethereum | 132 | 48 | 54,569 | 231 | 113 ドル |
| hyperevm | 80 | 17 | 2,774 | 56 | 1 ドル |
| worldchain | 1,553 | 15 | 1,263 | 4 | 0.09 ドル |
| monad・polygon・arbitrum・katana・unichain | 86 | — | 合計 約 500 | — | — |
- 差の多くはオラクルの値段での計算（robinhood は 362 件中 345 件が「式からの値」）。売った後の残りではない。

# 市場の表との突き合わせ
- **Robinhood の Morpho が表に無い**（markets.json の robinhood は 0 行。9 日分で 1 件 23 ドル）。Dune では 34 日で差 約 8.2 万ドル・清算者 87。うちの単位は fb_morpho_hold_robinhood（自己資金で担保を持つ形。止めてある。price_unreliable 7,287 回）だけ。担保は株のトークンが多く、同じ取引で現金に戻せるかが分かれ目（未確認）。Robinhood は Chainlink の競りの対応チェーンでもある。
- Worldchain の Morpho：件数は多いが中央値 0.09 ドル。追わない。
- Base・Ethereum・HyperEVM は表と同じ並び。

# 結論
- 仮説は当たり。チェーン・清算者ごとの規模は Dune で先に見る。ただし保存済みの結果は古いことがあり（Morpho は 80 日前）、絞り込み（チェーン別・期間）は変えられない。
- 稼ぎ手・偵察へ：(1) Robinhood の Morpho の勝者が、担保をどこで現金に戻しているか（受領書 3 件）。戻せるなら、今の清算の型で 1 単位。(2) 1inch の Aave の表で、Ethereum 以外の清算者の上位（手元の接続では絞り込めないので、ページを開いて読む）。

# 次に比べるもの
Robinhood の Morpho の 1 件あたりの「売った後の残り」と、Dune の差（中央値 175 ドル）。

# 追記（12-24 15:30）残りのダッシュボード
## Compound（https://dune.com/1inch/compound-liquidators 、2026-01-01〜12-20、保存 12-23）
- 清算 18,369 件（v3 の absorb 13,374・v2 4,995）・清算者 662。収入 1,233 万ドル・作り手への払い 486 万（39%）・ガス 29 万・損益 717 万ドル。
- 中央値は 0.68 ドル、1 ドル未満の「くず」が 11,753 件。v3 は absorb では収入 0、買い取り（buyCollateral、値引き 平均 5.2%）で稼ぐ。
## Spark（https://dune.com/1inch/spark-liquidators 、Ethereum・Gnosis、保存 12-23）
- 清算 3,984 件・清算者 157。上乗せ 367 万ドル・払い 149 万（40%）・ガス 15 万・損益 204 万ドル。中央値 0.15 ドル。払いが上乗せを超えて赤字の上位者もいる（0x22330d95… −1.8 万ドル）。
## Aave の最新の明細（集計 8899110、12-19 16:02〜12-21 01:43 の 40 件）
| チェーン | 件 | 上乗せ | ガス | 清算者 |
|---|---|---|---|---|
| polygon | 7 | 395.1 | 3.74 | 6 |
| avalanche | 5 | 178.1 | 97.46 | 5 |
| ethereum | 4 | 15.7 | 4.66（払い 38.3） | 4 |
| scroll | 3 | 10.8 | 0.08 | 3 |
| arbitrum・base・optimism・ink | 21 | 0.8 | 0.25 | — |
- Polygon は 1 件（0x5d294e25…、372 ドル）が大半。Avalanche はガスが上乗せの 55%（うちの測定「次のブロックでガスの競り」と合う）。うちの 9 日分の並び（Polygon が最大）と同じ。
## Morpho の最新の明細（集計 8896509、保存 10-05）
- Robinhood の大きい 1 件：PONS / USDG 38.5%、返済 6,034 ドル・差 1,029 ドル（市場の値段つき）、清算者 0x53a340f4…、取引 0x69bdca77…。担保は株ではなくミームのトークンもある。
## 読めなかったもの
- Venus（warcin、集計 3971034）：保存済みの結果が無い。Morpho 公式の清算者の成績（集計 6680830）は 1 者（0x36331e29…）だけの保存。chaininsight の「Liquidators Profit on Aave / Compound」は古い版（v2 の時代）で未読。
## 追加の結論
- Aave・Compound・Spark とも、Ethereum では上乗せの 36〜40% が作り手への払い。残り 6 割が清算者に残る（売る前）。上位は少数（Aave は 1 者で 22%）。
- Compound v3 の買い取り（値引き 5%）は、うちに単位が無い形。Dune の清算者 0xf000042d…（買い取り 476 回・払いは収入の 5%・損益 20.9 万ドル）がまねる相手の候補（未確認：チェーン）。

# 追記（12-24 16:00）清算以外のダッシュボード（オーナー指示「dune からもっと調査して」）
探した言葉：OEV・searcher・euler liquidation・fluid liquidation・moonwell・liquidations。「atomic arb」と集計の名前の検索はエラーで読めなかった。

## 1. Uniswap の TokenJar（溜まった手数料を UNI を燃やして受け取る）— 運営者ごとの損益がある
https://dune.com/house_of_wizard/uniswap-tokenjar-fees-burns-and-searcher-economics （集計 9072761、保存 11-16、期間 07-01〜11-04、値は「受け取った額 − UNI の費用 − ガス」の控えめな版。作り手への払いは入っていない）
| チェーン | 1 位の運営者 | 回数 | 手残り | 利ざや | プラスの回の割合 |
|---|---|---|---|---|---|
| Arbitrum | 0x16f09eaa… | 105（チェーンの 55%） | 27,291 | 2.6% | 74% |
| Arbitrum | 2 位 0x113cdac3… | 22 | 10,052 | 5.1% | 95% |
| Base | 0x9815527a… | 236（35%） | 311,246（うち 1 回が 292,428） | 12.5% | 37% |
| Base | 2 位 0xfcbb899b… | 130 | 4,837 | 0.4% | 45% |
| Ethereum | 0xfeefee6e… | 164 | 173,211 | 6.2% | 12% |
| Ethereum | 0xae2fc483… | 43 | −147,992（ガス 139,476） | −16% | 7% |
- 1 回に UNI が要る（L2 は 2,000 UNI、Ethereum は 4,000 UNI。1 回 約 8,000〜18,000 ドル）。利ざやはどのチェーンも 0 の近く。**Arbitrum だけ、プラスの回が 7〜9 割**。
- Robinhood も対象（8〜9 月に回数が急増）。この保存分の上位 40 行には Robinhood の行が出ていない（未読）。
- うちの記録：coverage_axes.md に Firepit として 12-23 に 1 行あり、「1.5 ETH に見えて残ったのは 0.0003 ETH」（Ethereum）。Arbitrum は見ていない。
- 分かれ目（未確認）：UNI を同じ取引の中で借りて返せるか（借りられれば元手なし）。Arbitrum の 1 位の受領書 3 件で確かめる。

## 2. Sonic の scUSD・scETH の償還の裁定（契約が公開・検証済み）
https://dune.com/h4md1/sonic-scusd-and-sceth-peg-arb-searcher
- 送り主 0x84AA3770…、契約 ScusdPeggerFlasher 0x53a9d18e…・ScethPeggerFlasher 0xaf993916…。Balancer V3（Beets）で手数料 0 で借りる → KyberSwap で額面より安く買う → Trevee（Rings）の Teller の bulkWithdraw で 1:1 に償還 → 返す。失敗すれば全部取り消し。
- 利益は契約の ArbExecuted（topic0 0xf2df36d3…）にそのまま出る。**保存済みの結果が無く、金額は未読**（イベントを中継から読めば測れる）。
- うちの単位は無い。型は fb_redeem_*（償還）と同じ。

## 3. Base の裁定の実態（30 日、06-16〜07-16）
https://dune.com/dogo/the-one-shot-searcher-myth-base-mev-30-days （説明文から。表の保存は無し）
- 「1 回だけで 1,000 ドル以上」に見える行の大半は、値段の付かないトークンを利益と数えた誤り。本物は 30 日で 287 件・約 11.7 万ドル。
- その 60% が 2 日（06-24・06-25 の急落）、道は WETH ↔ cbBTC ↔ USDC の三角。勝者は同じブロックに複数の番地から撃つ（1 番地は 1 ブロック 1 発なので）。優先手数料は急落のとき 約 20 倍。
- うちへの意味：成績表の「大きい利益」は、入れた側のトークンに値段が付いているかを先に見る（うちの frxUSD の 10.58 ドルも同じ疑いで止めてある）。

## 4. Moonwell の競り（Base、WETH の市場）
https://dune.com/jorel/moonwell-oev-dashboard （集計 6658962、保存 11-16、70 件）
- 清算者の取り分は 作り手側（プロトコル）の取り分の 約 25 倍（例：02-05 の 1 件で 112,021 対 4,386 ドル）。大半が 02-05〜02-06 の急落の 2 日。保存分の最後は 05-20。
- うちの本番の fb_liq_moonwell_split_base と同じ市場。急落の日にまとまる、というのは今までの見立てと同じ。

## 5. そのほか（中身は未読・古い）
API3 系の Silo（Arbitrum・Optimism）・Fluid（Arbitrum）・Kinza・Benqi・Rho の OEV、Morpho OEV（161094）、Euler Liquidations（63514、v1 の時代）、Venus - Liquidations（106914）。

## 稼ぎ手・偵察への引き継ぎ（優先の順）
1. Sonic の scUSD・scETH：ArbExecuted を 30 日分読み、回数・1 回の利益・相手が 1 者だけかを測る。プラスなら償還の単位を 1 本。
2. TokenJar（Arbitrum）：1 位の受領書で UNI の出どころ（借りているか・持っているか）を見る。借りられないなら元手が要るので見送り。
3. Robinhood の Morpho：担保の売り先。

# 追記（12-24 17:00）ほかのサイトと、Morpho の公式の API での確かめ直し
## 読めなかったサイト
- EigenPhi（MEV の順位表）：サイトが閉じていて、ブログに転送される。libMEV の API：応答なし（522）。Dune の「arbitrage」の検索はエラー。
## Morpho の公式の API（api.morpho.org/graphql の marketTransactions、type Liquidation。直近 14 日・全 16 チェーン。差は「今の値段」で数えた見込みで、当時の値段ではない。差が返済の 5 割を超える行は外した）
| チェーン | 件 | 差（ドル） | 清算者 | 大きい市場 |
|---|---|---|---|---|
| Base | 444 | 164,625 | 85 | cbZEC/USDC 78,708・cbBTC/USDC 44,816・cbXRP/USDC 20,736・WETH/USDC 8,395 |
| HyperEVM | 108 | 100,026 | 21 | kHYPE/WHYPE 82,021（うち 1 件 81,924）・AVLT/USD₮0 17,757（1 者が 52 件） |
| Ethereum | 146 | 28,681 | 50 | ynETHx/msETH 26,709（72 件） |
| WorldChain | 443 | 887 | 17 | WLD/USDC 937 |
| Unichain | 6 | 396 | 4 | wstETH/WETH |
| Polygon・Monad・Arbitrum・Arc・X Layer・Robinhood・Katana | 49 | 合計 約 216 | — | — |
- **Robinhood は 14 日で 6 件・3.6 ドル**（NVDA・QQQ の株のトークン）。Dune の 9 月の 8.2 万ドルは今は続いていない → 追わない（上の引き継ぎの 3 番を取り下げ）。
- AVLT（HyperEVM）と ynETHx（Ethereum）は、稼ぎ手が 12-23 に「担保を現金に戻せない（金庫に現金が無い）」と確かめた市場（notes/fb/2026-12-23-2052…・2125…）。勝者は自分の元手で払って担保を持ち続けている。**閉じ込めの決まりで、うちは送らない。**
- 残るのは Base（競りの市場）と、HyperEVM の kHYPE/WHYPE（1 件 8.2 万ドル・12-17）。kHYPE は前から「確認は任意」として残っていた項目。
- cbXRP/USDC（Base、14 日 2.07 万ドル、1 位 0x11E89279… が 10 件で 2.01 万ドル）：うちの本番の道に cbXRP があるかを確かめる（次の作業）。
## 使い方（稼ぎ手・偵察へ）
Morpho の清算は、Dune より公式の API のほうが新しい（当日まで）。scratchpad の mrh.py と同じ問い合わせで読める：marketTransactions(where:{type_in:[Liquidation],chainId_in:[…],timestamp_gte:…}) の txHash・market{collateralAsset loanAsset}・data{repaidAssets seizedAssets liquidator}。
