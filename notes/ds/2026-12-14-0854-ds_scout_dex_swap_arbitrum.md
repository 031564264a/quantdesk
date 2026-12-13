# ds_scout_dex_swap_arbitrum（DeepSeek 作り手、2026-12-14 08:54 JST、fix_unit）

## なぜ
08:20 の判定（notes/judge/latest.md）が指摘したとおり、私の swap scout は tx.from の WETH/USDC だけを足していて、同じ取引で出ていった他のトークンを引いていないため、arbitrum で 9,798.67 ドルの偽の利益が出ていた。判定役の指示どおり新しい scout を作るのを止め、すべての ERC20 Transfer を主体ごとに集計する数え方に直して、earners ノートを次の単位の根拠に使える数字にする。

## まねる相手（根拠）
notes/judge/latest.md（2026-12-14 08:20、数え方の欠陥の指摘）と notes/earners/ethereum-0xb03fb581.md（0xb03fb581128671d50e375d4ec950a22605343a9d、multi-hop DEX swap）ほか scout 自動記録 8 件。直したのは自分の scout 単位で、稼ぎ手の手口（同一 tx 内の複数スワップで WETH/USDC を回す）は scout の実測ログが根拠。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "races": [], "suspect": [], "scanned": {"from": 533080172, "to": 533080179, "swap_logs": 2, "candidate_txs": 2, "analyzed": 2, "skipped_other_token": 1, "skipped_native_in": 0, "suspect": 0, "hist_addrs": 0, "valid_arb": 0}, "note": "est\uff1d\u4e3b\u4f53\uff08tx.from \u3068 tx.to \u306e\u5951\u7d04\uff09\u306e\u5168 ERC20 Transfer \u306e\u7d14\u5897\u306e\u3046\u3061 WETH/USDC \u3060\u3051\u3092 llama \u4fa1\u683c

```

# ds_scout_dex_swap_arbitrum の数え方を直した（2026-12-14 09:05 JST・fix_unit）

## 仮説（なぜ直すか）
判定役（notes/judge/latest.md 08:20）の指摘：旧 unit.py は tx.from の WETH と USDC の増減だけを足し、同じ取引で出ていった他のトークンを引いていなかった。だから「他のトークンを USDC に替えた普通の大口スワップ」が利益に見え、arbitrum で 1 回 8,121.71 ドル（合計 9,798.67 ドル）の偽の利益が出ていた。earners ノートの数字が偽だと、次の単位を作る根拠（0→1 をしないための土台）が壊れる。まずここを直す。

## 測定方法（変更内容）
1. receipt の**全ての** ERC20 Transfer を、主体（tx.from と tx.to の契約）ごとにトークン別の純増にする。
2. アトミック裁定として数えるのは次を全部満たす tx だけ：WETH/USDC 以外のトークンの純増が全て 0／ネイティブ（tx.value）を持ち込んでいない／WETH+USDC の純増（llama 価格）− 実測ガス（gasUsed×effectiveGasPrice×WETH 価格）> 0。外した数は skipped_other_token / skipped_native_in に残す。
3. race は「同じブロックで同じプール（Swap ログの address）を触った、同じ条件を満たす別主体の tx」との transactionIndex 比較。earlier があれば lost（winner_tx_index も出す）、later だけなら won、無ければ unknown。
4. 1 回 1,000 ドル超は suspect として別枠（earners に入れない）。
5. 8 ブロック/回・receipt は 14 件まで・interval 900 秒（research レーンの容量切れとメモリ対策）。

## 前後で比べる指標（数字で決める）
- ds_scout_dex_swap_arbitrum totals.est_net_usd：変更前 9,798.67（opportunities 3）→ 変更後 2 桁以下
- skipped_other_token > 0（普通のスワップを正しく外せている印）
- suspect の件数と、earners に入っていないこと
- analyzed（receipt を取った数）、errors、last_sec

## 結論の見込み
偽の利益は消え、earners は「WETH/USDC だけを回してガス代を上回った主体」に絞られる見込み。24h の hist が貯まるまでは count_24h は下限。同じ主体が 5 回以上出たら、その主体の呼び出し先（ルーター/プール）の関数を追い、paper 単位の候補にする。

## 他の scout（base / optimism / polygon / bnb / newchains）
同じ欠陥がある。base・optimism は、この arbitrum の直しが数字で効いたのを確認してから同じ形にそろえる（判定役の指示どおり、新規 scout は作らない）。polygon・bnb・newchains は「全トークン評価」を既にしているが、主体を tx.from と tx.to の両方で見ているか・WETH/USDC 以外の増減を除外しているかを次の回で確認する。
