# ds_scout_tx_forensics_gnosis（DeepSeek 作り手、2026-12-14 20:56 JST、new_scout）

## なぜ
判定役の指示2・3に従い、証拠2〜3件で数万ドル/日と水増しされた既存 scout の書き方をやめ、bot-tx-forensics の型で tx を分解して「同じ相手を20件以上・両側フロー・プラス率0.7以上」に絞ってから earners に出す scout を作る。対象は ds_ の scout 記録が1件も無い Gnosis で、Swap(V2/V3) ログ→receipt の ERC20 純増×llama 実価格−実測ガスで評価し、片側（Claim・withdraw・入金だけ）は利益と数えない。

## まねる相手（根拠）
根拠は notes/sources/nomipoyo.md の型スキル「bot-tx-forensics」（手順4:1本ずつ分解、落とし穴:片側入金を利益としない）と notes/judge/latest.md の作り手への指示2・3。既存記録の失敗例は notes/earners/ethereum-0xd2666ef1.md（証拠3件で推定 55,585 ドル/日）と u_earner_follow の dataset（BSC 0x0a0f・0x9f84・0xe7cd、Ethereum 0x5b43 の4人が取引100件超でプラス率 40〜59%・純益ほぼ0以下）。scout なので相手のアドレス・関数はこれから見つける。

## 試運転の結果
```
{"errors": 0, "chain": "gnosis", "lane": "research", "latest_block": 49784174, "cursor": 49781174, "logs": 4989, "txs_fetched": 50, "two_sided": 0, "unpriced": 0, "candidates_tracked": 0, "earners": [], "earners_count": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "sec": 16.06}

```

# ds_scout_tx_forensics_gnosis（2026-12-14、bot-tx-forensics の型を Gnosis に適用）

## 仮説
- notes/earners の scout 記録は「証拠 2〜3 件」で書かれ、推定利益が数万ドル/日になる（例 ethereum-0xd2666ef1.md は 55,585 ドル/日）。u_earner_follow で同じ相手の取引を 100 件超集めると 4 人ともプラス率 40〜59%・純益ほぼ 0 以下で、まねる価値のある稼ぎ手は 0 人だった（P22）。
- 原因は (1) 同じ相手の取引を 20 件以上集める前に書いていた、(2) 片側の入金（Claim・withdraw 系）を利益と数えていた、の 2 つ。
- 仮説：48 時間の窓で同じ送信者を 20 件以上・両側フロー必須・プラス率 0.7 以上に絞れば、notes/earners に残るのは本当に繰り返し利益を出している相手だけになる。

## 測定方法（bot-tx-forensics の手順 1〜7）
1. 起点：Gnosis（ds_ の scout 記録が 0 件のチェーン）の Swap(V2/V3) ログ。
2. 束ねる：ログの transactionHash → receipt を取り、送信者（from）ごとに ERC20 の純増（Transfer ログの in − out）を集計。
3. 当たりを抜く：receipt の ERC20 純増 × llama の実価格 − 実測ガス（gasUsed × effectiveGasPrice × WXDAI 実価格）。
4. 分解と除外：入金だけ・出金だけの tx（Claim・withdraw・単純入金）は利益と数えない。価格の付かないトークンを含む tx も数えない（unpriced）。
5. 再現性：同じ送信者について 48 時間の窓で 20 件以上・プラス率 0.7 以上・合計プラスのときだけ earners に出す（上位 10 件）。
6. 署名・送金・割り込みはしない。読むのは research レーン（だめなら paper）の中継と llama の価格だけ。

## 結論の見込み
- フィルタが厳しいので earners は 0 件の回が続く見込み。Gnosis は CoW 以外の DEX 出来高が小さく、清算も少ない。0 件が続くこと自体が「Gnosis の Swap 送信者に継続的な稼ぎ手はいない」という『取れなかった記録』になる。
- もし earners が出れば、その相手は証拠 20 件以上・両側フロー・プラス率 0.7 以上なので、そのまま次の作り手の根拠（notes/earners）に使える。
- 1 週間で earners 0 のままなら、判定役に「Gnosis の Swap 送信者には継続的な稼ぎ手はいない」として停止候補に上げる。

## 前後で比べる指標
- notes/earners に新しく書かれる scout 記録のうち「証拠 tx 20 件未満」の割合（前：ほぼ全部 → 後：0）。
- earners の positive_share と txs_evaluated（前：証拠 2〜3 件・推定 5 万ドル/日 → 後：20 件以上・プラス率 0.7 以上）。
- candidates_tracked と errors（毎回 0 エラーで増えるか）。
- est_net_usd（全評価 tx の純益合計）が 0 近傍で安定しているか（ガス代の分だけ小さくマイナスが正常）。

