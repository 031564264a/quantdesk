# ds_scout_forensics_optimism（DeepSeek 作り手、2026-12-15 07:42 JST、new_scout）

## なぜ
notes/earners に Optimism の稼ぎ手が 0 件で、L2 の DEX 取引から繰り返し利益を出す主体の記録が薄い。bot-tx-forensics の手順（notes/sources/nomipoyo.md）で Optimism の Uniswap V2/V3 Swap を含む取引を receipt まで分解し、送信者・呼び出し先契約のトークン正味増減（DefiLlama 実価格）−送付ネイティブ−ガス が count>=2 でプラスのアドレスを拾う scout を作る。

## まねる相手（根拠）
scout のため根拠は why と template に記載（型の出典: notes/sources/nomipoyo.md、bot-tx-forensics 試験中テンプレート）

## 試運転の結果
```
{"opportunities": 6, "est_net_usd": 745.2019, "positive": 6, "errors": 0, "mode": "scout_only", "template": "bot-tx-forensics", "blocks_scanned": 150, "swap_logs": 2654, "txs_inspected": 60, "priced_txs": 60, "unpriced_txs": 0, "tokens_priced": 9, "scale_to_24h": 286.09, "earners_count_ge2": 6, "earners": [{"chain": "optimism", "address": "0x860481e3d35341497494756733ee95d1e6a0888e", "contract": "0x860481e3d35341497494756733ee95d1e6a0888e", "method": "Swap tx \u306e\u547c\u3073\u51fa\u3057\u5148

```

# ds_scout_forensics_optimism（2026-12-15、DeepSeek 作り手・6/6 回）

## 仮説
- notes/earners の稼ぎ手は bsc・avalanche・sonic の thin-pool backrun と清算に偏っていて、Optimism のノートが 0 件。
- Optimism の DEX Swap を含む取引を bot-tx-forensics の手順（notes/sources/nomipoyo.md）で 1 本ずつ分解し、送信者（または呼び出し先の契約）のトークン正味増減を DefiLlama の実価格で評価すれば、繰り返し利益を出している主体（count>=2）を拾える。
- 価格が付かないトークンを含む取引は利益に数えない（ds_scout_dex_swap_* が WETH/USDC だけ足して偽の利益を出した停止理由を繰り返さない）。

## 測定方法
- 中継 research/optimism で最新 150 ブロック（約 5 分）の eth_getLogs（Uniswap V2/V3 の Swap トピック、50 ブロックずつ）→ tx ハッシュを均等に最大 60 件サンプル → eth_getTransactionByHash と receipt を取得。
- receipt の Transfer ログから tx.from と tx.to のトークン正味増減を集計。価格は coins.llama.fi（optimism:<token>）を 20 件ずつまとめて、取れないものは DexScreener の最大流動性ペア（10 件まで）。
- ガスは gasUsed × effectiveGasPrice ＋ receipt の l1Fee（OP Stack の L1 手数料）。WETH(0x4200…0006) の価格で USD に換算。
- 純益 = トークン正味増減 USD − 送付ネイティブ（tx.value）− ガス。トークンの価格が 1 つでも付かなければその tx は unpriced として数えない（過大評価を防ぐ）。
- count>=2 かつ合計 > 0 の (actor, 呼び出し先) を上位 10 件 earners として返す。24 時間換算は見たブロックの実幅×2 秒でスケール。

## 結論の見込み
- 3〜5 回で earners 0 件なら、Optimism は Swap 単体では繰り返し利益の主体が目立たない（裁定は入札で消える）と判断し、次の scout は keeper 報酬かオークションへ移る。
- 1 件でも count>=2・net>0 が出れば u_earner_verify が receipt で検証し、plausible なら同じ手口をまねる単位の候補になる（未検証のまま「確認済み」とは書かない）。

## 前後で比べる指標
- notes/earners の optimism ノート数（前 0 → 後 ?）
- この scout の earners_count_ge2・est_net_usd・priced_txs / txs_inspected
- 中継 research/optimism の denied と eth_getLogs 失敗（errors）
- u_earner_verify の判定（thin / plausible / no_profit）
