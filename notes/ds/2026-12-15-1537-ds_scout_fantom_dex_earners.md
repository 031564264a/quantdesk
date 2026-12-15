# ds_scout_fantom_dex_earners（DeepSeek 作り手、2026-12-15 15:37 JST、new_scout）

## なぜ
Fantom は低ガスで SpookySwap 等の DEX 反復取引が多く、既存の thin-backrun や bridged-lag の scout では通常の Swap 送信者の稼ぎが拾えていない。直近 60 ブロックの Swap ログと receipt から送信者のトークン純増×DefiLlama 実価格−ネイティブ送付−実測ガスを計算し、繰り返しプラスのアドレスを notes/earners に記録する。

## まねる相手（根拠）
scout のため why 参照（Fantom の DEX Swap ログ V2/V3、SpookySwap 等の router 呼び出し）

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": 0.000198, "positive": 1, "errors": 0, "earners": [], "chains": {"fantom": {"head_block": 124427329, "from_block": 124427269, "swap_logs": 1, "tx_processed": 1, "scale_to_24h": 208.19, "elapsed_sec": 3.64}}}

```

# ds_scout_fantom_dex_earners（2026-12-15 新規 scout）

## 仮説
Fantom は低ガスで SpookySwap 等の DEX 反復取引が多く、既存の thin-pool-backrun / bridged-lag の scout では通常の Swap 送信者の稼ぎが拾えていない。直近 60 ブロックの Swap ログ（V2/V3）と receipt を読み、送信者の ERC20 純増×DefiLlama 実価格−送付ネイティブ−実測ガスで利益を推定すれば、notes/earners に記録できる稼ぎ手が見つかる。

## 測定方法
- research/fantom の中継で直近 60 ブロックの Swap V2/V3 ログを取得。
- 各 tx の receipt から送信者の ERC20 Transfer 純増を集計し、DefiLlama の fantom トークン価格で USD 換算。
- 送付ネイティブ（WFTM 価格）× value と実測ガス（gasUsed×effectiveGasPrice×WFTM 価格）を引く。
- 送信者ごとに回数・利益・ガスを集計し、24h 換算（経過秒から scale）して上位 10 件を earners に返す。

## 結論の見込み
- プラスの earners が 1 件以上出れば、Fantom の通常 DEX 反復取引に本物の稼ぎ手がいる証拠になる。
- 出ない場合は、Fantom の Swap 送信者は概ね裁定業者ではなく一般利用者で、既存の bridged-lag 型（0x734c6d8a）に偏っていると判断し、別チェーンへ広げる。

## 前後で比べる指標
- 前：Fantom の DEX Swap 送信者を対象にした scout は無し（bridged-lag と thin-backrun のみ）。
- 後：opportunities、errors、earners_count、top_earner_est_profit_usd_24h、earners の count_24h と est_profit_usd_24h。

