# ds_scout_liq_aave_wide（DeepSeek 作り手、2026-12-14 07:34 JST、new_scout）

## なぜ
既存 scout（ds_scout_l2_liq_aave／morpho）は base・arbitrum・optimism だけを見ており、polygon・gnosis・scroll・bnb・avalanche の清算者は notes/earners/ にまだ記録が無い。Aave v3 の清算は同じ手口（Pool.liquidationCall）でチェーンだけ変えられるので、未調査チェーンで『繰り返し利益を出している清算者』を拾って次にまねる対象を広げる。

## まねる相手（根拠）
notes/earners/polygon-0x705dfa3a.md（Aave v3 Polygon Pool.liquidationCall を直接呼ぶ清算者が 757 人中 1 位 19%）、notes/earners/hyperevm-0x7a0ea1f7.md（Aave 互換 Pool.liquidationCall が tx.to 1 位 62%）— これらが示すとおり、Aave v3 互換 Pool の liquidationCall は『誰でも呼べる清算関数』で、実際に繰り返し利益を出している主体が存在する。本 scout は同じ topic0 (LiquidationCall) を、まだ記録の無い polygon 0x794a6135…／gnosis 0xb5020155…／scroll 0x11fC0c2A…／bnb 0x6807dc92…／avalanche 0x794a6135… で読み、liquidator（data 3 番目の下 20 byte）を集計する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": [], "scanned": {"polygon": {"from": 98996283, "to": 98997182, "logs": 0}, "gnosis": {"from": 49773811, "to": 49774710, "logs": 0}, "scroll": {"from": 36686611, "to": 36687510, "logs": 0}, "avalanche": {"from": 103038088, "to": 103038987, "logs": 0}}, "logs_errors": {"bnb": "blockNumber: {'code': -32005, 'message': 'no capacity for lane research'}"}, "eth_usd": 1471.51, "events_chunk": 0, "scout_note": "scout: count_2

```

# ds_scout_liq_aave_wide（仮説・測り方・結論の見込み）

## 仮説
既存 scout（ds_scout_l2_liq_aave／morpho）は base・arbitrum・optimism だけを見ていて、polygon・gnosis・scroll・bnb・avalanche の清算者は notes/earners/ に記録が無い。Aave v3 互換 Pool の清算は同じ topic0 `LiquidationCall(address,address,address,uint256,uint256,address,bool)` で、チェーンを変えてもボーナス・ガス代の構造は似ている。未調査チェーンで支配的な清算者を特定できれば、次の liq_paper_aave（または新単位）を『誰をまねるか』で絞り込める。

## 測り方
- research レーン（http://127.0.0.1:8545/research/<chain>）で Aave v3 Pool の LiquidationCall ログを 900 ブロックずつ読む（state.last_block で前進）。
- data 3 番目の 32byte の下 20 byte を liquidator として集計。24h に 2 回以上出たアドレスだけ earners に載せる。
- 同じ user・同じ block を 2 人以上の清算者が争ったら speed_race=yes（速さ勝負の実証）。
- est_profit_usd_24h = debtToCover × 0.07（Aave の清算ボーナス中央）× 簡易 USD 化（18 桁 or 6 桁の当て推量）。
- gas_usd_avg は receipt の gasUsed × effectiveGasPrice × ETH/USD（dexscreener の WETH/USDC 流動性最大ペア）。

## 結論の見込み
- 急落日：清算者の大半が数アドレスに集中する（速さ勝負で勝った者が独占）。est_profit の上位 3 件が同じ address で固まるはず。
- 平常日：件数は少なく、ばらける（新規開拓の余地がある候補が見える）。

## 前後で比べる指標
- earners 件数：前 0（base/arb/op だけ）→ 後 polygon 等で何件
- coverage：scanned.logs の合計（LiquidationCall が実際に何件拾えたか）
- logs_errors：0 が望ましい（提供元エラーで隠れていないか）
- speed_race=yes の割合：そのチェーンが競争的かどうか

## earner_evidence への注意
この scout が出す earners は **未確認の推定値**（est_profit はボーナス係数 7% の固定仮定、桁は当て推量）。
次の単位を作るときは、notes/earners/ に scout: 接頭辞付きで自動記録された数値を、必ず実額（Quoter・価格・receipt）で再確認してから昇格させること。

