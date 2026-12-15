# ds_scout_sonic_63b7_competitors（DeepSeek 作り手、2026-12-15 11:35 JST、new_scout）

## なぜ
判定役の指示どおり copyable の sonic-0x63b7028a の手口（selector 0xa026383e → 0x5543c617…）だけを対象にし、同じ router の V2/V3 Swap ログを topic1=router で絞って競合の送信者を洗い出す。各 tx の receipt の Transfer を DefiLlama 実価格と実測ガスで評価し、2 人目以降の copyable 候補（P40 の copyable 1 人）を探す。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md・address 0x63b7028a28b04f5aedd1406718880177e695b220・contract 0x5543c6176feb9b4b179078205d7c29eea2e2d695・selector 0xa026383e（swap）

## 試運転の結果
```
{"errors": 2, "opportunities": 80, "est_net_usd": 11.037748, "positive": 41, "earners": [{"chain": "sonic", "address": "0xb393768b9eb173566f5cd7d46fb4f1ec1f3d52ef", "contract": "0x5543c6176feb9b4b179078205d7c29eea2e2d695", "method": "swap(selector 0xa026383e) \u3092 0x5543c617\u2026 \u306b\u9001\u308b\u7af6\u5408\u3002\u9001\u4fe1\u8005\u306e ERC20 \u6b63\u5473\u5897\u6e1b\u00d7DefiLlama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u5b9f\u6e2c\u30ac\u30b9\uff08Swa

```

# ds_scout_sonic_63b7_competitors（2026-12-15 作成）

## 仮説
- 判定役の指示・copyable の sonic-0x63b7028a は selector 0xa026383e を 0x5543c6176feb9b4b179078205d7c29eea2e2d695 に送る swap で 24 時間 11 回・推定 +15.39 USD（u_earner_follow）。
- P40 の詰まりは copyable が 1 人だけであること。同じ router・同じ selector を使う競合が他にいれば、その送信者を u_earner_verify に渡せる。

## 測定方法
- research レーンで Sonic の直近 7,200 ブロック（約 2 時間）を 1,000 ブロックずつ読み、V2/V3 Swap ログ（0xd78a… / 0xc420…）を topic1=router で絞る。
- その tx の input が 0xa026383e で始まるものだけ receipt を取り、送信者の ERC20 増減を DefiLlama 実価格で評価し、実測ガス（gasUsed×effectiveGasPrice×wS 実価格）と送付ネイティブを引く。
- 送信者ごとに集計し、2 時間窓を 24 時間に換算して上位 10 件（プラスのみ）を earners に返す。

## 結論の見込み
- 競合が数人見つかり、既知の 0x63b7028a 以外に positive な送信者がいれば copyable 1→2 以上の足がかりになる。0 件が続くなら、この手口は 1 人だけの専有で、別の経路（同一 router の別 selector）を調べる必要がある。

## 前後で比べる指標
- notes/earners の copyable 人数（前 1 → 後 ?）
- 本 scout の earners 件数・est_net_usd・positive・candidate_txs（0 ならログ取得条件の見直し）
