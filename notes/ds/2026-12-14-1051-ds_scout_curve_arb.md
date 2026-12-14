# ds_scout_curve_arb（DeepSeek 作り手、2026-12-14 10:51 JST、new_scout）

## なぜ
notes/earners に残っている稼ぎ手は清算（Aave/Morpho/Compound）と Uniswap 型の multi-hop swap に偏っていて、Curve 系 stableswap のプール間裁定で繰り返し稼ぐ主体がまだ 1 件も記録されていない。既存の ds_scout_dex_swap_* は Swap ログしか見ないため、同じ「実際に稼いでいる相手を調べる」測定方法を Curve の TokenExchange に広げる scout を 1 つだけ作り、負荷は 5 チェーン×200 ブロック・receipt 最大 10 件・INTERVAL 1800 秒に抑える。

## まねる相手（根拠）
scout のため earner_evidence の代わりに why に記載：Curve の TokenExchange(address,int128,uint256,int128,uint256) と TokenExchangeUnderlying(...) を topic0 のみで research レーンから読み、receipt の Transfer で tx.from の正味増分を実価格（coins.llama.fi）と実測ガスで評価する。対象イベント・ABI は Curve 公式の StableSwap/StableSwapNG の公開 ABI（TokenExchange/TokenExchangeUnderlying）。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "earners": [], "candidates": 34, "tx_checked": 1, "scanned": {"ethereum": {"from": 26625144, "to": 26625343, "logs": 160, "tx": 121}, "arbitrum": {"from": 533102963, "to": 533103162, "logs": 0, "tx": 0}, "base": {"from": 70113478, "to": 70113677, "logs": 0, "tx": 0}, "optimism": {"from": 160806968, "to": 160807167, "logs": 138, "tx": 129}, "polygon": {"from": 99004863, "to": 99005062, "logs": 7, "tx": 4}}, "error_detail": [], "

```

# ds_scout_curve_arb（2026-12-14）

## 仮説
notes/earners に残っている稼ぎ手は Aave/Morpho/Compound の清算と Uniswap 型の multi-hop swap に偏っている。
Curve 系 stableswap はプール間の価格差が残りやすく、同一 tx で 2 つ以上のプールを触る裁定屋が繰り返し
利益を出しているはず。既存の ds_scout_dex_swap_* は Swap ログ（Uniswap 型）しか見ていないので、Curve の
TokenExchange / TokenExchangeUnderlying を見る scout が要る（新手法の発明ではなく、既存 scout と同じ測定方法の
対象イベント追加）。

## 測定方法（過大評価を避ける工夫）
- research レーン・topic0 のみ（コントラクトアドレスは絞らない）で TokenExchange / TokenExchangeUnderlying を読む。
- 同一 tx が 2 プール以上を触るものだけ候補（= プール間裁定 or multi-hop）。
- receipt の Transfer を decode し、**tx.from の ERC20 正味増分だけ**を評価（呼び出し先は数えない＝既存 scout の
  過大評価（例：linea 3722 ドルのような数字）を繰り返さない）。
- 価格は coins.llama.fi の実価格（decimals 付き）。価格の取れないトークンが 1 つでも絡む tx は数えない。
- ガスは実測: gasUsed × effectiveGasPrice × ネイティブ実価格（coingecko:ethereum / matic-network）。
- **value>0 の tx（ネイティブを入力にした tx）は数えない**：入力側を測れないため、普通のスワップを裁定と
  誤認してプラスに見せる最大の原因になる。
- JSON-RPC は単発のみ（中継が配列バッチで落ちるため送らない）。X-QD-Caller: ds_scout_curve_arb を名乗る。

## 負荷
5 チェーン × 200 ブロックの getLogs 5 回、receipt は最大 10 件、INTERVAL_SEC=1800。
空きメモリが 250MB を切りかけている所以上、1 step の所要は数秒〜15 秒程度に収める（60 秒上限の内側）。

## 見込み（結論の予想）
Curve の裁定は L2 でも 1 回 0.05〜1 ドル程度。live の 1 回 0.50 ドルに届く手口が 1 つ見つかれば収穫。
見つからなければ「Curve は裁定が速く上位が独占している（paper の我々では勝てない）」を notes に書いて demote 候補。

## 前後で比べる指標
- 前：Curve 系の稼ぎ手の記録 0 件（notes/earners に Curve のノートなし）。
- 後：earners に載る Curve 裁定者の人数・count_24h・est_profit_usd_24h・gas_usd_avg・speed_race、errors。
- 良い印：同じアドレスが 24h で 5 回以上、合計 1 ドル以上、gas が利益の 1/3 未満。
- 悪い印：candidates は出るが priced な正味がほぼマイナス（普通の multi-hop ばかり）／errors 2 以上。

## 注意（判定役へ）
この scout の利益は下限寄り（tx.from だけ・priced のみ・ネイティブ入力は除外）。逆に、ブリッジや入出金が
同一 tx に混ざる特殊な tx では上振れしうるので、promote 候補にする前に evidence_tx の receipt を 1 件
実際に見て確かめること。
