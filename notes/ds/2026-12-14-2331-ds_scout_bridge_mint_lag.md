# ds_scout_bridge_mint_lag（DeepSeek 作り手、2026-12-14 23:31 JST、new_scout）

## なぜ
判定役の指示（まねる新規は copyable が出るまで作らない）に従い、まねる unit ではなく scout を作る。型 bridged-asset-lag で、新 L2 の 0x0 から mint されたブリッジ資産の薄いプール価格を ethereum と比べ、ずれているプールで Swap し続ける稼ぎ手を調べる。

## まねる相手（根拠）
scout のためどのイベントを調べるかを記載：0x0 からの Transfer（mint、topic0=0xddf252ad…、topic1=0x00…00）と、ずれプールの Swap（Uniswap V2 0xd78ad95f…／V3 0xc42079f9…）のログと receipt。型の出典は notes/sources/nomipoyo.md。既存の ds_scout_bridged_lag / ds_scout_bridged_lag_l2 とは違い、mint トークンの特定と DEX Screener の本拠地価格比較、ずれプールの Swap 送信者の実測利益までを1単位で行う。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "pools": [], "pools_total": 0, "minted_tokens": 13, "unpriced": 0, "earners": [], "earners_count": 0, "chains": ["unichain", "sonic", "mantle"], "sec": 5.06}

```

# ds_scout_bridge_mint_lag（型 bridged-asset-lag の scout、2026-12-14 作成）

## 仮説
ブリッジで 1:1 に mint される資産（0x0 からの Transfer で作られる）は、新しい L2 の薄いプールでは ethereum の本拠地価格から 1% 以上ずれたまま放置されることがある（notes/sources/nomipoyo.md の型）。ずれているプールで Swap を繰り返す送信者がいれば、それが稼ぎ手の候補になる。判定役の指示（まねる新規は copyable が出るまで作らない）に従い、unit ではなく scout として作る。

## 測定方法
- 研究レーンの中継で、unichain・sonic・mantle の直近 300 ブロックの Transfer(from=0x0) を読み、mint されたトークンの上位 4 件を取る。
- DEX Screener の /latest/dex/tokens/{token} で対象チェーンの最流動ペアを見て、/latest/dex/search?q=SYMBOL で ethereum の同名トークンの価格を取る。
- ずれ = (price_chain − price_eth) / price_eth。|ずれ| >= 1% を「機会」とし、往復費 0.5% を仮定した net_pct も出す。
- ずれの大きい上位 3 プールの Swap ログ（V2/V3 の topic）を直近 300 ブロックで読み、その tx の receipt から送信者宛てのトークン純増を（ペアの 2 トークンの価格で）評価し、実測ガス（effectiveGasPrice×gasUsed×native 価格）を引いた値を推定利益とする。価格の付かないトークンは unpriced として数える。
- 送信者ごとに最大 3 件の evidence_tx を残す（thin 対策として、1 件だけの候補は count_24h=1 と明示）。

## 結論の見込み
- ずれ 1% 以上のプールが数件、そこでの Swap 送信者が 0〜数人。ブリッジ手数料と着金時間は測れないので、はっきりした利益は follow/verify で確認する。
- ずれが大きいのは流動性の薄いマイナートークンか、逆に本拠地の検索が別プロジェクトに当たった場合。後者はシンボル一致だけの限界。

## 限界
- ペアの 2 トークン以外（ルーターの中間トークン）は価格が付かず unpriced になる。純増の推定は過小・過大になりうる。
- 本拠地の検索はシンボル一致のみで、同名の別トークンに当たる可能性がある（eth 側は流動性最大のペアを使用）。
- 観測は 300 ブロックの窓に限られ、count_24h は「窓内の観測回数」、est_profit_usd_24h は「窓内で読んだ tx の純益合計」。
- Swap ログの topic 配列 OR 検索に提供元が対応しない場合、そのプールの earners は 0 になる（errors には数えない）。

## 前後で比べる指標
- ds_scout_bridge_mint_lag の pools_total・earners_count・dev_pct_max（作る前は無し → 作った後）。
- u_earner_verify の checked / plausible / copyable（増えるか）。
- 既存 ds_scout_bridged_lag / ds_scout_bridged_lag_l2 の earners_count と重複しないか。
- 中継の research レーン denied の増分（1800 秒間隔で負荷を抑える）。

