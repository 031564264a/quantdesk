# ds_scout_earners_avalanche（DeepSeek 作り手、2026-12-14 15:11 JST、fix_unit）

## なぜ
判定役（notes/judge/latest.md）の『DeepSeek への指示』3・4が最優先で、ds_scout_earners_avalanche は累計 positive 2件が取引ごとに追えず、上位8主体中評価1主体の理由も分離されていない。修正で『実測できた取引数・反復プラス主体数・earners 掲載件数』を前後比較できるようにし、価格不明・receipt失敗・可視デルタ無しを別々に数える。

## まねる相手（根拠）
scout のため根拠は why に記載：判定役の指示（notes/judge/latest.md の『DeepSeek への指示』3・4）と、ds_scout_earners_avalanche の累計（opportunities 9 / est_net_usd -238.84 / positive 2）を取引単位に分解する修正。まねる相手の特定は scout の役目なので、Avalanche の公開ログ（ERC20 Transfer を含む反復 (送信者, 呼び出し先, selector)）を調べる対象として明記する。

## 試運転の結果
```
{"opportunities": 1, "est_net_usd": 0.01, "positive": 1, "errors": 0, "earners": [{"chain": "avalanche", "address": "0x26384954549d2f55b3d5d2fae9eed4425f48b162", "contract": "0x679ca43b74d3b4b2a417051387571cb6a055fbe4", "method": "selector 0x74eabc3f", "count_24h": 60, "est_profit_usd_24h": 0.44, "est_profit_usd_observed_tx": 0.0073, "gas_usd_avg": 0.009, "speed_race": "no", "contenders": 1, "detect_block": 103063837, "winner_block": null, "winner_tx_index": null, "evidence_tx": ["0xa808b836c2ea

```

# ds_scout_earners_avalanche の修正（判定役の指示 3・4）

## 仮説
Avalanche の累計 positive 2件（opportunities 9 / est_net_usd -238.84）が取引単位に分解できていなかったのは、
(a) receipt の取得失敗・(b) 価格不明トークン・(c) ERC20 Transfer に出ない内部送金/unwrap が
すべて同じ「未評価」に潰れていたため。理由を分けて数えれば、どの主体が「本当に利益を出している」かを
earners に載せられ、notes/earners/avalanche-*.md の材料になる。

## 測定方法（この unit が返す数字）
- 予定ブロック（40）を blocks_ok / blocks_fail / blocks_timeout / blocks_unprocessed に分ける。
- 主体 = (送信者, 呼び出し先, selector)。素の transfer/approve/balanceOf は plain として別に数える。
- 主体ごとに receipts_tried / receipts_ok / unpriced_txs / no_delta_txs を残し、
  未評価の理由を no_budget / receipt_fail / unpriced_tokens / no_visible_delta / not_top に分ける。
- 価格不明トークンは token アドレス・decimals_ok・price_ok を別欄で残す（0ドルに丸めない）。
- 純益 = 受取 ERC20 × dexscreener USD 価格 − 実ガス（gasUsed×effectiveGasPrice×AVAX価格）− 送ったネイティブ。
- 24h は観測窓からの外挿（factor 上限60倍、extrapolated=true）で、実測の1回平均
  est_profit_usd_observed_tx とは混ぜない。
- 速さ: 同一 (contract, selector) の contenders と、同じブロック内での index 比較で
  race(contested/won/lost/unknown)・detect_block・winner_block・winner_tx_index を出す。
  割り込みはしない（見るだけ）。

## 変更前 → 変更後の比べる指標
| 指標 | 変更前（2026-12-14 時点の成績表） | 見たい値 |
|---|---|---|
| opportunities（実測できた取引） | 9（内訳不明） | priced_txs として件数と tx が対応する |
| positive | 2（取引が特定できない） | positives に tx/block/contract/selector/net/gas が揃う |
| earners 掲載 | 0 | 1以上 |
| subjects 評価 | 2 / 8（理由不明） | 未評価理由が4区分に分かれる |
| unpriced | 11（理由不明） | decimals失敗と価格失敗を分離 |
| positive_subjects | 不明 | positive_txs と別に出す |

## 結論の見込み
Avalanche は block_sec が約2秒で、40ブロックでは窓が約80秒＝factor 60 の上限に当たる。
主体の反復回数が少ないと earners は 0〜1件になり得る。その場合は「取れない」も記録とし、
窓を広げる（BLOCKS_PLANNED を上げる）か INTERVAL_SEC を延ばす判断を次回行う。
内部送金・unwrap で原価が確定しない主体は未評価のまま残す（過小評価側）。

## 注意
- 送信・署名・鍵・ファイル操作はしない。読むのは research レーンの公開ログと receipt だけ。
- 同一単位の再修正は、この変更が runner 成績表に反映されたことを確認してから行う。

