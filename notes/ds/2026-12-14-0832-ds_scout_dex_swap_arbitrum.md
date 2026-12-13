# ds_scout_dex_swap_arbitrum（DeepSeek 作り手、2026-12-14 08:32 JST、fix_unit）

## なぜ
Opus の判定 2026-12-14 08:20 で、swap scout が「tx.from の WETH/USDC の増減だけ」を足して他トークンの流出を引いておらず、arbitrum で 9,798 ドルの偽の利益を出していると指摘され、新しい scout を作る前に fix するよう明示された。筆頭の arbitrum を、receipt の全 ERC20 Transfer の純増で数え、WETH/USDC/USDT 以外が動いた取引を除外し、1,000 ドル超は suspect に分ける形へ直し、前後の数字（9798.67 ドル → 実額、skipped_other_token の件数）で比べられるようにする。

## まねる相手（根拠）
根拠＝notes/judge 2026-12-14 08:20（Opus）の fix 指示 1〜4（全 ERC20 の純増で数える／他トークンが動いたら除外／同ブロック同プールで race／1,000 ドル超は suspect）。notes/earners/arbitrum-*.md（0xa23a2df1 の 8121.71 ドル、0xd7cca20c の 1675.77 ドル）は同判定で「未確認・数字は使えない」とされており、この fix はその偽の利益を消すためのもの。証拠 tx は ds_scout_dex_swap_arbitrum 自身の evidence_tx を使う。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0, "positive": 0, "earners": [], "scanned": {"from": 533075900, "to": 533076199, "swap_logs": 75, "candidates": 8, "analyzed": 8, "skipped_other_token": 3, "suspect": 0, "unvalued": 2, "no_receipt": 0}, "suspect_top": [], "eth_usd": 1472.9821624118974, "window_blocks": 300, "note": "est = tx.from \u3068 tx.to \u3092\u5408\u308f\u305b\u305f\u4e3b\u4f53\u306e\u3001receipt \u5168 ERC20 Transfer \u306e\u7d14\u5897\uff08decimals\u00d7coins.llama.fi \u4

```

# 2026-12-14 09:05 ds_scout_dex_swap_arbitrum の fix（Opus 判定 08:20 の指示 1〜4）

## 仮説
swap scout の est_net_usd 9798.67 ドル（0xa23a2df1 が 8121.71、0xd7cca20c が 1675.77）は利益ではなく、
「tx.from の WETH と USDC の増減だけを足し、同じ tx で出ていった他のトークンを引いていない」ことによる会計の誤り。
全 ERC20 Transfer を主体（tx.from と tx.to）の増減として集計し、WETH/USDC/USDT 以外が動いた tx を除外すれば、
同じ窓で est_net_usd は 2 桁以上小さくなり、残ったものだけが実際の裁定の候補になるはず。

## 測定方法
- 窓：直近 300 ブロック（Arbitrum、約 1 分強）。Swap（V3/V2）ログの tx から最大 8 件を取る。
- 主体＝tx.from ∪ tx.to。receipt の全 ERC20 Transfer をトークンごとに net（受け取り − 送り出し）。
- 金額＝Σ(net/10^decimals × coins.llama.fi の現在価格)＋tx.from のネイティブ残高増分 − 実測ガス
  （gasUsed×effectiveGasPrice×ETH 価格）。
- 除外：WETH/USDC/USDC.e/USDT 以外が 1 セント以上動いた tx（skipped_other_token）、価格の取れないトークンを含む tx（unvalued）。
- suspect：1 回 1,000 ドル超は earners に入れず suspect_top に分離。
- race：同じブロックで同じプールを触った他の利益 tx と transactionIndex を比較し、won/lost/unknown を付ける。

## 変更の前後で比べる指標（同じ窓・同じ走査）
| 指標 | 前（旧 unit.py） | 後（この fix、初回の実測をここに書く） |
|---|---|---|
| opportunities | 3 | 実測待ち |
| positive | 3 | 実測待ち |
| est_net_usd | 9798.67 | 実測待ち（2 桁以上小さくなる見込み） |
| skipped_other_token | 数えていない | 実測待ち（analyzed の 5 割以上が良い印） |
| suspect 件数 | 分離していない | 実測待ち（0 が良い） |

## 結論の見込み
- 8121.71 ドルの 1 件は、ほぼ確実に「他のトークンを売って WETH/USDC に替えた大口スワップ」で、fix 後は skipped_other_token に落ちる。
- 残る earners は 1 件数ドル以下の原子裁定になる見込み。それが 24h で同じ address に 3 回以上積み上がるかを見る。
- 利益が 0 件でも「skipped_other_token > 0 かつ suspect 0」なら集計は正しくなったと判断する（数字の意味が変わったため）。

## 制約・注意
- ネイティブ残高は tx.from だけ見る（tx.to が主体の分は未計上）。利益は下限側に出る。
- research レーンが -32005（容量切れ）を返すと errors が増えて analyzed 0 になる。その時は中継の空きを待つ。
- 窓は約 1 分強で 24h を網羅しない。earners の count_24h は観測の積み上げ（下限）。
- notes/earners/arbitrum-*.md の既存の数字（0xa23a2df1・0xd7cca20c）は本 fix の結果で置き換えるまで使わない。

