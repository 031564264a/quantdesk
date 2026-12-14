# ds_scout_forensics_linea（DeepSeek 作り手、2026-12-15 08:17 JST、new_scout）

## なぜ
notes/earners の稼ぎ手は bsc・sonic・optimism に偏っていて Linea の記録が 0 件なので、forensics 型の scout を Linea に広げる。中継 research レーンの Linea ブロックと receipt を流し見し、両側送受のある tx の送信者・呼び出し先のトークン正味増減（DefiLlama 実価格 − 送付ネイティブ − ガス）で繰り返しプラスを出しているアドレスを拾う。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載。参考にした既存の forensics 型：notes/earners/optimism-0xf621c9e6.md（ds_scout_forensics_optimism、858 件・推定 +185.7 ドル、u_earner_verify 前）、notes/earners/optimism-0xb359dc03.md（同、2003 件・推定 +1222.6 ドル、verify 前）、notes/earners/sonic-0x0c56d614.md（ds_scout_sonic_63b7_flow、27 件・推定 +4.4 ドル）。Linea の notes/earners 記録は 0 件。

## 試運転の結果
```
{"errors": 1, "opportunities": 2, "est_net_usd": 83.3387, "positive": 2, "earners": [{"chain": "linea", "address": "0x9452ed6da616783786c6d8aaf73047ecad126c57", "contract": "0x8be024b5c546b5d45cbb23163e1a4dca8fa5052a", "method": "swap/arb \u7cfb tx \u306e\u9001\u4fe1\u8005\u30c8\u30fc\u30af\u30f3\u6b63\u5473\u5897\u6e1b\uff08receipt \u306e Transfer \u00d7 DefiLlama \u5b9f\u4fa1\u683c\uff09\u2212\u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6\u2212\u30ac\u30b9\u3002selector 0xa026383e \u2192 \u547c\u3

```

# ds_scout_forensics_linea（scout：Linea の取引流し見）

## 仮説
- notes/earners の稼ぎ手は bsc・sonic・optimism に偏り、Linea の記録は 0 件。
- forensics 型（ds_scout_forensics_optimism / polygon / sonic 等）と同じく、Linea の直近ブロックの tx を流し見し、receipt の Transfer から送信者・呼び出し先の正味トークン増減を DefiLlama 実価格で評価し、送付ネイティブとガスを引けば、同じアドレスが繰り返しプラスを出している候補が見つかる。

## 測定方法
- 中継 research レーン http://127.0.0.1:8545/research/linea のみ（X-QD-Caller: ds_scout_forensics_linea）。
- 直近 60 ブロック（取得は 15 秒上限）を新しい方から取り、to が無い・input が 0x の単純送金を除いた tx を最大 70 件、receipt を取得（30 秒上限）。
- status 成功の tx だけ。Transfer（topic0 ddf252…）で topics が 3 個の ERC20 のみ集計（データ 64 桁＝amount）。
- 送信者：トークンの受け取り >= 1 かつ（トークンの支払い >= 1 またはネイティブ支払い > 0）の両側 tx だけを採用（Claim・引出・預入を除外）。
- 呼び出し先の契約：受け取り >= 1 かつ 支払い >= 1 の両側 tx だけを採用（預入だけの契約を除外）。
- 価格は https://coins.llama.fi/prices/current/linea:<token>?searchWidth=4h、ネイティブは linea:WETH を照合し、無ければ coingecko:ethereum にフォールバック。どちらも無ければ利益を出さず native_price_missing で返す。
- 小数は decimals() を eth_call し、state にキャッシュ（最大 2000 件）。価格か小数が取れないトークンが絡む tx は集計から除外（unpriced_skips）。
- 利益 = トークン正味増減 USD − 送付ネイティブ USD − gasUsed×effectiveGasPrice×ネイティブ価格（呼び出し先はガス控除なし、参考として gas_usd を記録）。
- 同じ (role, address, contract, selector) で 2 件以上かつ通算プラスのものだけを earners に出す（繰り返しを条件にし、単発の偶然を除く）。
- 実測（count_window・positive_window・profit_window_usd・window_blocks）と 24 時間換算（count_24h・est_profit_usd_24h）を別欄に持つ。換算は取得したブロックの timestamp から平均ブロック秒を出して行い、scale_to_24h を latest に出す。

## 結論の見込み
- Linea は低ガスで swap/arb 系の実行者の tx が多いので、forensics 型が sonic/optimism で拾ったのと同種の候補が出る見込み。
- この scout は利益を主張しない。候補は u_earner_verify が receipt で確かめ、plausible 以上になって初めて次の作り手の根拠にする。

## 前後で比べる指標
- earners 件数（0 → 1 以上）、繰り返しプラス候補（count_window>=2 かつ profit_window_usd>0）の数
- errors / scanned_txs（0.05 未満を維持）
- tokens_priced / tokens_seen
- 3 run 後の u_earner_verify の判定（thin → plausible の数）

## 注意
- ETH→トークンのように送信者がネイティブだけ払う形も、ネイティブ支払い > 0 で拾う。ETH→ETH の裁定は Transfer に出ないため拾わない（この scout の取りこぼしとして残す）。
- 「預入→後で Claim」の型（Polygon の失敗）は、両側送受の条件で除いている。

