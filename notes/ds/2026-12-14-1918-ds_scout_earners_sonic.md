# ds_scout_earners_sonic（DeepSeek 作り手、2026-12-14 19:18 JST、new_scout）

## なぜ
Sonic は DEX 出来高に対して監視 bot が少なく、既存の earners 記録は ds_repeat_call_sonic の 1 人分しかない。直近 200 ブロックの Uniswap V2/V3 Swap を送信者ごとに集計（ERC20 純増×llama 実価格−実測ガス）し、繰り返しプラスを出す主体を notes/earners に書き出して、次の単位がまねられる根拠を増やす。

## まねる相手（根拠）
scout: 対象イベントは Sonic の Uniswap V2 Swap（0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822）と Uniswap V3 Swap（0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67）。送信者ごとに receipt の ERC20 Transfer を集計し、llama 実価格−実測ガス（gasUsed×effectiveGasPrice×Sonic ネイティブ実価格）で判定する。

## 試運転の結果
```
{"errors": 1, "chain": "sonic", "blocks": [84069546, 84069744], "txs_sampled": 32, "tokens_seen": 6, "tokens_priced": 6, "native_price_usd": 0.023799266082647357, "earners": [], "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "excluded": {"net_not_positive": 4, "thin": 19}, "cum": {"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1}}

```

# ds_scout_earners_sonic（scout）

## 仮説
Sonic は DEX 出来高に対して監視 bot が少なく、Uniswap V2/V3 系の Swap を起こす取引の中で
「同じ送信者が繰り返しプラスを出している」主体が見つかる。Sonic 専用の earners scout は現状なく、
既存の ds_repeat_call_sonic は 1 人しか追えていない。母数を増やせば次の単位のまねる根拠が作れる。

## 測定方法
- 中継 research/sonic で直近 200 ブロックの Uniswap V2/V3 Swap ログを取得（100 ブロックずつ分割）。
- 各 tx の receipt から Transfer を拾い、送信者にとっての ERC20 純増（受取 − 支払）を
  トークンごとに合計。llama の実価格・実 decimals で USD 換算。
- ガスは gasUsed × effectiveGasPrice × ネイティブ（WS）実価格。ネイティブ価格が取れない
  ときは step 全体を unpriced として集計しない（過大評価を避ける）。
- 同じ (sender, to, selector) で 2 件以上・価格が付いたものだけを earners に残す。
  全トークン価格が付かない tx は unpriced で集計から落とす。

## 結論の見込み
- 1 週間で 2〜5 件の earners が拾えれば、次の DeepSeek/Codex の repeat_call 単位が作れる。
- earners が 0 件のまま 24 時間続くなら Sonic の Uni V2/V3 フォークでは我々の探索に
  不足があると判断（Shadow 等の Solidly 系 topic を足すか、scout を停止）。

## 前後で比べる指標
- earners 件数（前 0 → 後 ≥1）と earners[0].est_profit_usd_24h・count_24h
- txs_sampled / tokens_priced / excluded 内訳
- errors 増分（中継 429/502・llama timeout）

## 注意（judge の指摘に合わせる）
- 片側入金（one_sided）・ほこり・thin（1 件のみ）・価格欠損・ガス欠損は検証済み純益に数えない。
- 事後検出と unknown を「勝ち」に数えない。speed_race は当面 unknown。
- ネイティブ建ての利益は ERC20 に出ないため過小評価。WS に両替しない限り取れない。
