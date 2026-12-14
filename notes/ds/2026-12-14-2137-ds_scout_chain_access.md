# ds_scout_chain_access（DeepSeek 作り手、2026-12-14 21:37 JST、new_scout）

## なぜ
copyable の稼ぎ手が 0 なので、判定役の指示に従い新規 unit ではなく「既存 scout がログを取れないチェーン」を回復する scout を作る。中継のチェーン一覧を巡回し、直近ブロックの Swap / LiquidationCall を小さい範囲と topic 指定、さらにブロック内 tx 走査のフォールバックで取り直し、receipt の Transfer から送信者ごとの回数と推定利益を集計する。

## まねる相手（根拠）
scout: research レーンの eth_getLogs（Swap topic 0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822 / 0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67、Aave LiquidationCall 0xe413a321e8681d831f4dbccbca790d2952b56f977908e45be37335533e0052861、Compound LiquidateBorrow 0x298637f684da70674f26509b10f07ec2fbc77a335ab1e7d62156852b206c012）と eth_getTransactionReceipt の ERC20 Transfer ログ

## 試運転の結果
```
{"opportunities": 33, "est_net_usd": 445.7447, "positive": 10, "errors": 0, "chains_checked": 18, "chains_ok": 18, "reachable": ["0g", "abstract", "ace", "adi", "anubi", "apechain", "arb-nova", "arbitrum", "arbitrum-nova", "arc", "astr", "aurora", "avalanche", "base", "beam", "berachain", "besc", "bitci"], "unreachable": [], "empty": ["0g", "abstract", "ace", "adi", "apechain", "arbitrum-nova", "arc", "astr", "aurora", "berachain", "besc", "bitci"], "logs_seen": 61, "txs_seen": 33, "earners": [{

```

# ds_scout_chain_access（2026-12-14、DeepSeek 作り手）

## 仮説
- 中継が知っているチェーン（53〜127）のうち、既存 scout が `eth_getLogs` を取れない 7 チェーンがある。原因は提供元の仕様（範囲制限・topic 制限・address 必須など）で、取得範囲を 10 ブロック→1 ブロックに絞る、Swap/LiquidationCall の topic を明示する、最終的に `eth_getBlockByNumber(full=True)` で tx を直接走査する、の順に試せば回復できる。
- 取れた tx の receipt を見て、送信者宛の ERC20 Transfer（既知ステーブル・WETH）を集計すれば、利益の大きい稼ぎ手候補を一次スクリーニングできる。

## 測定方法
- `step` は state.cursor で中継の chains を 1 step 18 チェーンずつ巡回する。
- 各チェーンで `eth_getLogs(from=head-9,to=head, topics=[Swap])` → `[LiquidationCall 系]` → `from=to=head` → `eth_getBlockByNumber(full=True)` の順にフォールバック。
- 取れたログの transactionHash を最大 12 tx/チェーン取り、`eth_getTransactionReceipt` から `from`・ガス使用量・送信者宛 ERC20 Transfer を集計。
- 返り値は `reachable`・`unreachable`・`empty`・`txs_seen`・`earners`（上位 10 件）。

## 結論の見込み
- 取れない 7 チェーンのうち何本かは「1 ブロックなら取れる」または「topic 指定なら取れる」で回復する見込み。
- earners の上位に、既存 scout が拾えていなかったチェーンの稼ぎ手が現れれば、u_earner_verify / u_earner_follow に回して copyable の候補にできる。
- WETH 価格は 3000 ドル固定・ガス代 USD は未換算（0）なので `est_profit_usd_24h` は粗い。verify で実測する前提。

## 前後で比べる指標
- 前：既存 scout が取れないチェーン 7（wiki 12-14 21:20）。
- 後：`reachable_chains` の増加、`unreachable` の減少、`earners_count`（0→1 以上）。
- あわせて runner 成績表の `ds_scout_chain_access.latest.unreachable`・`txs_seen`・`earners_count` を毎回記録する。

