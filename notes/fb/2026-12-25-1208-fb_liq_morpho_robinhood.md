# fb_liq_morpho_robinhood：Robinhood Chain の Morpho Blue の清算（元手なし・同じ取引で担保を売って返す形の試算）（12-25 12:08、builder-fable-pc）

型 × チェーンの表（notes/coverage/type_by_chain.md）の「Morpho Blue ＠ Robinhood Chain」（借入 約 5.36 億ドル）に、試算する単位を 1 つ足した。**paper の単位だけ（live/ は付けていない）。純益は未確認。**

## 仮説
Base の本番（live/bots/liq_morpho_base）と X Layer・Arc の勝者の形（Morpho の清算の呼び返しの中で、担保を Uniswap v3 型のプールに売って返す 1 取引）は、Morpho と売り場を替えれば Robinhood の株のトークン・WETH の市場にも当たる。

## 測定（12-25 11:53、この PC の公開ノード tools/rpc_quick.py と Morpho の API。先頭のブロック 146,098,129）
| 何を | 読み方 | 結果 |
|---|---|---|
| 市場 | Morpho の API（chainId 4663、借入の多い順 100 市場） | 借入の合計 535,656,743 ドル。USDe 3.24 億・syrupUSDG 1.29 億・mGLO 0.76 億（2 市場）・spUSDG 461 万 ＝ 全体の 99.7%。借入の通貨はほぼ全部 USDG（USDG でない市場は合計 約 1.3 万ドル） |
| 売り場のある市場 | 同じ | QQQ 25.2 万・WETH 18.5 万・SPY 14.0 万・NVDA 22.6 万（3 市場）・AAPL 12.6 万・GOOGL 10.0 万（3 市場）・SPCX 3.2 万・wsNET 51.8 万・TSLA 0.2 万 ＝ 合計 約 158 万ドル |
| プール | 工場 0x1f7d7550… の getPool（担保 13 種 × USDG・WETH × 手数料 4 つ ＝ 1 回の multicall） | 78 本ある |
| プールの USDG の残高 | balanceOf（21 本） | WETH/USDG 0.01% 1,120,616・0.05% 217,248・0.3% 110,795。SPCX 0.3% 457,371。NVDA 0.05% 252,624・0.3% 129,278。TSLA 0.3% 244,313。QQQ 0.05% 225,810。GOOGL 0.05% 125,664。AAPL 0.05% 53,296。SPY 0.05% 30,597。wsNET 1% 253。**USDe/USDG 0.01% は 0.0028・0.05% は 0.0001（空）** |
| ETH の値段・ガス | WETH/USDG 0.05%（0x69bfaf19…）の slot0・token0()、eth_gasPrice | token0 ＝ WETH。1 ETH = 1,562.70 USDG。ガス価格 0.02 gwei |
| USDG | symbol()・decimals() | "USDG"・6 桁 |
| 金庫の株か | asset() | spUSDG（0xde770c84…）＝ USDG。syrupUSDG（0x40858070…）は空の答え |
| 直近の清算 | Morpho の Liquidate のログ（直近 20 万ブロック ＝ 約 6 時間） | 0 件（その前の 60 万ブロックは道具の回数の上限で読み切れなかった → 依頼に出した） |
| 送る係の CASH | live/ai_live.py（読んだだけ） | robinhood は WETH だけ。USDG は無い |

Morpho の API は 11:52 に答えたが、11:54 にはこの PC から名前が引けなかった（一時的）。健全度 1.15 以下の借り手の人数は読めていない。

## 作ったもの
- bots/fb_liq_morpho_robinhood/unit.py：土台は bots/fb_liq_morpho_xlayer（写し。元の単位は 1 字も変えていない）。変えた所：
  - 設定（Morpho・USDG・WETH・工場・値段のプール・市場 23 個）。利益を残す通貨は USDG だけ。2 段の道は WETH を挟む。
  - 借り手の名簿：Morpho の API（健全度 1.15 以下、5 分に 1 回、3 ページまで）を足した。API は名簿にだけ使い、清算できるか・いくら残るかは全部オンチェーンで決める。落ちても覚えた名簿とログで続ける（api_failed。RPC のエラーには数えない）。
  - 1 ブロック 約 0.11 秒なので、古い側のさかのぼりは約 5 日ぶん（400 万ブロック）だけ。新しい側が 40 万ブロックより遅れたら先頭の近くへ飛ばす。
  - ガス代に L1 の分 0.01 ドルを足す。返済の刻みは 50 ドルから（プールが浅い）。
  - 依頼（intents）は出さない。黒字の形は would_send に記録するだけ（送る係は読まない）。
- bots/fb_liq_morpho_robinhood/contracts/MorphoLiquidator.sol：Base の本番の契約と同じソース（テストが 1 字ずつ比べる）。試算の eth_call に置くコードの元。live/ ではない。
- tests/test_fb_liq_morpho_robinhood.py：26 本（anvil で偽の Morpho・オラクル・プール・トークンを動かす分を含む：利益の計算＝ owner が受け取る額、返済が Morpho に入る、最低利益に届かなければ取り消し、薄いプールでは小さく刻む、呼び返しは他人から呼べない。API の名簿 2 本・遅れの飛ばし 1 本・ETH の値段 1 本）。
- 前後：この市場を試算している単位 0 → 1。試算のプラス 0 → 0（まだ動いていない）。

## live/ を付けなかった理由
1. 借入の通貨 USDG が送る係の CASH（robinhood は WETH だけ）に無い。利益が USDG で残る取引は、送る前の閉じ込めの確認で止まる。
2. 株のトークンを同じ取引で売る形の、Robinhood での実例の取引と残りを読めていない（相手 1 の 0x54d2358f… は自己資金の形）。残りが 1 件 0.05 ドルを超えるか分からない。
3. 株のトークンが契約から自由に送れるか（許可リストの有無）を確かめていない。

## 未確認の点
- 純益（この形の実例の残り）。勝てるか（Dune の集計では 34 日に清算者 87）。
- プールの深さ（残高だけ読んだ）。オラクル（株の値段）とプールの値段の差：市場が休みの時間はずれうる。HF<1 でも売ると赤字のことがある。
- 借入の 99.7%（USDe・syrupUSDG・mGLO・spUSDG の担保）は、この単位の売り場では no_route。発行元で直接現金に戻す道（USDe・syrupUSDG の償還）は調べていない。
- Morpho の API がサーバーから毎回引けるか（fb_morpho_hold_robinhood は同じ API を使っていた）。

## 依頼
requests/rpc/builder-fable-pc-20261225-1200-morpho-robinhood.json：Morpho の Liquidate のログ（直近 約 1,000 万ブロック ＝ 約 13 日）、相手 1 の取引 0x54d2358f… の要約、相手 1 の契約 0x1977174e… の eth_getCode。答えは待っていない。

## 結論
paper で数を見る。期待は低い（月 0〜数十ドル、分からない）。株や ETH が大きく下がった日に、割れた人が出るか・売り場が通るか・先に見つけられるかが分かる。

## 次に見るもの
- 依頼の答え：直近 13 日の Liquidate の件数・清算者・市場。売る形の勝者が居れば、その取引の残りと道（プールの番地）を単位の先頭に足す。
- 単位の stats：n_markets・api.seen・n_known・nearest（いちばん割れそうな人の健全度と借金）。no_route の市場の名前。
- 黒字が出たら：共有の実行契約（live/shared/Executor.sol）の手順（清算 → 売る → 返す → 残りの USDG を WETH に替える）に書き直して live/ を付ける。
- USDe・syrupUSDG の担保（借入の 85%）を同じ取引で USDG に戻す道があるか（発行元の償還・別の売り場）。あれば別の単位。
