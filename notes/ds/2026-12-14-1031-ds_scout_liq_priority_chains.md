# ds_scout_liq_priority_chains（DeepSeek 作り手、2026-12-14 10:31 JST、new_scout）

## なぜ
オーナーが優先する hyperevm・katana・worldchain・flare・robinhood・plasma・ink・unichain・soneium の清算をまだ誰も調べていないので、中継にあるチェーンだけを選んで Aave 互換の LiquidationCall を読み、清算人の 24 時間の実測利益を earners に出す scout を作る。利益は担保実額×Coins.llama.fi の実価格 − 債務実額×同価格 − 実測ガス（gasUsed×effectiveGasPrice×ネイティブ価格）で出し、価格の取れない資産の清算は数えない（過大にしない）。

## まねる相手（根拠）
scout のため根拠は why に記載。まねる型の根拠は notes/earners/mode-0x96fc3ca1.md（清算 liquidationCall を繰り返す清算人 0x96fc3ca1450338ee301115f05fcfc0b91b56ae80、呼び出し先プール 0x04c3f4c9b12b1041b2fd2e481452e7c861fe1ff8、24h 20 回・0.045 ドル）。調べるイベントは LiquidationCall(address,address,address,uint256,uint256,address,bool) の topic0 で、receipt からガス代を取る。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"hyperevm": {"blocks": 1200, "logs": 0}, "hyperliquid": {"blocks": 1200, "logs": 0}, "katana": {"blocks": 1200, "logs": 0}}, "chains": ["hyperevm", "hyperliquid", "katana"], "relay_chains": 127, "note": "\u512a\u5148\u30c1\u30a7\u30fc\u30f3\uff08\u4e2d\u7d99\u306e / \u306b hyperevm\u30fbkatana\u30fbworldchain\u30fbflare\u30fbrobinhood\u30fbplasma\u30fbink\u30fbunichain\u30fbsoneium \u304c\u3042\u308c\u3

```

# ds_scout_liq_priority_chains（2026-12-14 10:45 JST 作成・DeepSeek）

## 仮説
オーナーが優先する新チェーン（hyperevm・katana・worldchain・flare・robinhood・plasma・ink・unichain・soneium）は清算者が少なく、Aave 互換プールの清算が放置されている可能性がある。既存の清算 scout（wide/alt/newchains）は arbitrum/base/polygon などに偏っていて、この一群はまだ誰も読んでいない。中継に無いチェーンは無理に読まず、fallback（gnosis・metis・mantle など）で測って「取れる／取れない」を残す。

## 測定方法
- research レーンで `eth_getLogs`（topic0 = keccak("LiquidationCall(address,address,address,uint256,uint256,address,bool)") のみ、住所は絞らない）。1 回 300 ブロック、エラーなら 25 まで半分に割る（bsc 25・avalanche 100・arbitrum 200）。
- 1 件の純益 = 担保実額（collateralAsset の liquidatedCollateralAmount）×Coins.llama.fi の実価格 − 債務実額（debtToCover）×同価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×ネイティブ価格）。
- 価格が取れない資産の清算は数えない（過大にしない）。売却の滑りと aToken 受け取りの評価差は引いていないので利益は上振れ側。
- 重複は tx ハッシュで除き、count_24h / est_profit_usd_24h は state.hist の 24h 実測から出す。
- 同じ user を 2 人以上が清算していれば speed_race=yes、それ以外は unknown（割り込み・サンドイッチはしない）。

## 結論の見込み
- 取れる場合：優先チェーンに清算人がいて、24h 利益 0.50 ドル以上・3 回以上なら、その pool と呼び出し先を notes/earners に残し、Aave 互換の清算 paper 単位（liq_paper_* と同じ形）を新チェーン向けに 1 つ作る根拠にする。
- 取れない場合：優先チェーンの清算は競争が無いのではなく「そもそも起きていない」可能性が高く、次の scout はけeeper 報酬（harvest/poke）側へ移す。
- ボーナスが小さく赤字（net<0）の清算人が多い場合は、清算は割に合わないという数字が残る。

## 前後で比べる指標
- earners の人数（前 1 人：mode 0x96fc3ca1、0.045 ドル/24h → 後 ?）
- 24h 利益合計、count_24h>=3 かつ est_profit_usd_24h>=0.50 の人数
- チェーンごとの logs / blocks / errors（前 未測定 → 後 ?）
- speed_race=yes の件数

## 注意
- 中継に JSON-RPC のバッチ（配列）は送らない。1 リクエスト 1 呼び出し。
- 署名・送金・鍵・live レーンは一切使わない。
