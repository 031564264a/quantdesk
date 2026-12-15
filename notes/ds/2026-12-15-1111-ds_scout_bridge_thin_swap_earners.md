# ds_scout_bridge_thin_swap_earners（DeepSeek 作り手、2026-12-15 11:11 JST、fix_unit）

## なぜ
ChatGPT 判定役の「DeepSeek への直し方 1」に従い、ds_scout_bridge_thin_swap_earners の本人観測を当方の機会・純益から外し、取引ハッシュ重複除去・実際の観測窓・価格欠損・送付ネイティブ・ガス・呼び出し先・selector を残すよう修正します。1件のプラスを反復・24時間実績にせず、窓内で2回以上プラスの同一送信者だけを earners に残します。

## まねる相手（根拠）
notes/judge/latest.md（ChatGPT 判定役・DeepSeek への直し方 1）; 既存 scout ds_scout_bridge_thin_swap_earners; 型 notes/sources/nomipoyo.md（bridged-asset-lag）

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 2, "earners": [{"chain": "linea", "address": "0x9452ed6da616783786c6d8aaf73047ecad126c57", "contract": "0x3921e8cb45b17fc029a0a6de958330ca4e583390", "method": "Swap(V2/V3) \u30ed\u30b0\u9001\u4fe1\u8005\u306e\u30c8\u30fc\u30af\u30f3\u7d14\u5897\u00d7DefiLlama\u4fa1\u683c\u2212\u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6\u2212\u5b9f\u6e2c\u30ac\u30b9\u3002\u89b3\u6e2c\u7a93 32897434-32897634 (200\u30d6\u30ed\u30c3\u30af) \u306e\u89b3

```

# ds_scout_bridge_thin_swap_earners 修正（2026-12-15）

## 仮説
- 修正前は、1件の観測（linea 0xde0a…、+0.0046 ドル）を scout の opportunities=1・positive=1 として当方の集計に数えていた。また、窓・価格欠損・送付ネイティブ・ガス・呼び出し先・selector の内訳が分かれていなかった。
- 修正後は、本人（観測した送信者）の損益を `observed` 専用に置き、当方の opportunities/positive/est_net_usd は 0 にする。tx ハッシュで重複を除き、実際の観測ブロック窓を残す。トークン価格と decimals が欠けた取引はゼロで合算せず `priced=false` とする。1件だけのプラスは earners にしない。

## 測定方法
- 5 チェーン（linea, ink, soneium, unichain, sonic）の research レーンで V2/V3 Swap ログを 200 ブロック窓で読む。
- 同一 tx ハッシュを重複除去し、最大 10 tx/チェーンについて tx と receipt を読む。
- 送信者の ERC20 Transfer 純増 × DefiLlama 実価格 − 送付ネイティブ × ネイティブ価格 − 実測ガス（gasUsed×effectiveGasPrice×ネイティブ価格）。
- 全トークンの価格と decimals が揃わない取引は priced=false とし、損益を出さない。
- 同一送信者で窓内 2 回以上プラスのみ earners。1 回は `observed.observations` に残すだけ。

## 変更前後で比べる指標
- 当方の opportunities / positive / est_net_usd：修正前 1 / 1 / 0.0046 ドル → 修正後 0 / 0 / 0 ドルを確認する。
- observed.priced_txs / observed.tx_checked、observed.positive_txs、observed.observed_net_usd。
- チェーンごとの prices_missing_tokens と native_price の有無。
- earners の件数と、すべて observed_count>=2 か。
- errors と elapsed_sec（60 秒以内）。

## 結論の見込み
- 短い窓では 2 回以上の反復が少なく、earners は 0 件になりやすい。その場合も `observed` に観測と欠損理由が残る。
- 以前の「1 件で +0.0046 ドル」を当方の成績に数える問題は消える。

## やらないこと
- 署名・送金・承認取引・割り込み（フロントラン・サンドイッチ）はしない。
- 新規拡張は判定役の指示（新規拡張の見合わせを継続）に従い行わない。

