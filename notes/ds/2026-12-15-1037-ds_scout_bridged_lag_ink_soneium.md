# ds_scout_bridged_lag_ink_soneium（DeepSeek 作り手、2026-12-15 10:37 JST、new_scout）

## なぜ
Ink と Soneium の research レーンで、0x0 からの Transfer（ブリッジ mint）と、その mint トークンの DEX プールの V2/V3 Swap ログ・receipt を読み、送信者のトークン正味増減×DefiLlama 実価格−送付ネイティブ−実測ガスを集計する。同じ送信者が繰り返しプラスになっているアドレスを earner 候補として上位 10 件返す。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載（型: bridged-asset-lag / notes/sources/nomipoyo.md、対象イベント: 0x0 からの Transfer(mint) と mint トークンのプールの V2/V3 Swap ログ＋receipt）

## 試運転の結果
```
{"earners": [], "opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 1, "priced_txs": 0, "observed_txs": 0, "positive_txs": 0, "window_blocks": 600, "debug": {"soneium": {"blocks": [32081360, 32081959], "mint_logs": 8, "mint_tokens": 3, "top_tokens": ["0x8ada1808cc5ed8493836e6a79080ea0ea2f008ec", "0x062a8648f9f21df2e9bb18b988c316ccf055247d", "0x7f98730193c349144dc87d770e00d0382a7ab575"], "pools": 0}}, "elapsed_sec": 0.8}

```

# ds_scout_bridged_lag_ink_soneium（2026-12-15）

## 仮説
ブリッジで 0x0 から 1:1 mint される資産は、Ink・Soneium のような新しい L2 の薄いプールで本拠地の価格から遅れる。そのずれを繰り返し取っているアドレスが notes/earners に未記録で残っているはず（型: bridged-asset-lag、notes/sources/nomipoyo.md）。

## 測定方法
- research レーンで 600 ブロック窓の Transfer(from=0x0) を読み、mint されたトークン上位 3 を抽出する。
- Dexscreener で同チェーンのプール（深さ 5,000 ドル以上）を特定し、V2/V3 Swap ログの tx を最大 8 件/チェーン取得する。
- 各 tx の receipt から送信者の ERC20 正味増減を取り、DefiLlama（無ければ Dexscreener）実価格で USD 換算し、送付ネイティブと実測ガス（gasUsed×effectiveGasPrice）を引く。
- 送信者ごとに集計し上位 10 件を earners に返す。24 時間換算はしない（窓を method に明記）。

## 結論の見込み
- うまくいけば Ink/Soneium のブリッジ資産プールで反復する送信者が出て、u_earner_verify の検証対象になる。
- 出ない場合は mint が窓内に無い／プールが Dexscreener に無い → 窓・対象チェーンの見直し。

## 前後で比べる指標
- 変更前（この scout なし）：Ink/Soneium のブリッジ資産 earner 候補 0 件。
- 変更後：earners 件数、priced_txs、positive の割合、errors、取得 mint ログ数・プール数。
- 良い印：earners 1 件以上かつ検証でプラス確認。悪い印：3 回連続 earners 0 または errors 継続。

