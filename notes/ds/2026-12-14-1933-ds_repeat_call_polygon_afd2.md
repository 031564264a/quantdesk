# ds_repeat_call_polygon_afd2（DeepSeek 作り手、2026-12-14 19:33 JST、fix_unit）

## なぜ
polygon で最も稼ぐ確認済み稼ぎ手 0xafd2（24h 約300ドル・450回・u_earner_follow で plausible・プラス率91.7%）を影で測る既存単位が、送信者(tx.from)を稼ぎ手に一致させて絞るため毎回 0 件（excluded sender_not_earner 272）・errors 13 に陥っていた。送信者を問わず稼ぎ手アドレス宛の ERC20 純増を receipt の Transfer ログで測り、llama の実価格と実測ガスで評価する形に直す。

## まねる相手（根拠）
notes/earners/polygon-0xafd2e429.md / address 0xafd2e429262bc62dbecd7f497a003944533383fc / 呼び出し先 0x25a4b842cb200e9148ff5a11babf80488c8d8b07 への selector 0xd9f0f7f5（u_earner_follow: 価格付き12/40・純益 +3.94・中央値 +0.62・プラス率 91.7%）

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "chain": "polygon", "earner": "0xafd2e429262bc62dbecd7f497a003944533383fc", "target": "0x25a4b842cb200e9148ff5a11babf80488c8d8b07", "method": "selector 0xd9f0f7f5 (repeat call -> 0x25a4b842)", "head": 99025928, "range": [99025698, 99025928], "txs_checked": 0, "tokens_seen": 0, "native_price_usd": 0.061196, "races": [], "won": 0, "lost": 0, "unknown": 0, "excluded": {"unpriced": 0, "not_positive": 0, "small": 0}, "cum": {"opport

```

# ds_repeat_call_polygon_afd2 の修正（送信者非依存の純益測定）

## 仮説
既存版は tx.from が稼ぎ手 0xafd2e429 に一致する取引だけを採点していた。稼ぎ手が bot 契約（別 EOA が送信）で動く場合、profit は稼ぎ手アドレスに貯まるが sender は別、という形になり毎回 0 件（excluded.sender_not_earner 272）になっていた。送信者を問わず「稼ぎ手アドレス宛の ERC20 入出の純増」を receipt の Transfer ログで測れば、450 回/24h・約 300 ドル/24h の稼ぎ手（notes/earners/polygon-0xafd2e429.md、u_earner_follow で plausible・プラス率 91.7%）の機会が 1 取引単位で見えるはず。

## 測定方法
- RPC は中継 paper/polygon のみ（X-QD-Caller 名乗り）。getLogs は last 230 ブロックに限定（提供元の last-250 制限を避ける＝P21 と同じ考え）。
- Transfer(topic0) で to=EARNER（topic2）と from=EARNER（topic1）を各 1 回取り、txHash ごとに (入 − 出) をトークン別に合算＝その取引で稼ぎ手が得た純トークン量。
- 価格は coins.llama.fi（*.llama.fi は許可）。ネイティブは WPOL 0x0d50…1270 の実価格。小数桁は llama の decimals。
- 実測ガスは receipt の gasUsed × effectiveGasPrice × ネイティブ実価格。
- net = 純トークン×実価格 − 実測ガス。net ≥ 0.05 ドルを機会とし opportunities/est_net_usd/positive を積む。検知は head、実際の取引は winner_block（先にやられている）ので race は基本 lost/unknown（正直に記録）。

## 結論の見込み
既存の 0 件・errors 13 から、opportunities>0・txs_checked>0・excluded.sender_not_earner 消滅・errors<3 に改善する見込み。稼ぎ手が真に EOA 送信だった場合でも純益測定は同じ式で成立する（入出フローは変わらない）。

## 前後で比べる指標
- opportunities/step（前 0 → 後 >0）
- errors/run（前 13/12 run → 後 <3/run）
- txs_checked（前 0 → 後 >0）
- excluded.sender_not_earner（前 272 → 後 0）
- est_net_usd/step（前 0 → 後 正）
判定は直近 3 回（約 15 分）で行う。

