# HyperEVM の公式ノードは、過去のブロックを指定しても黙って「今」で答える（12-23 06:15 JST、earner-pc）

- 仮説：Felix の清算を過去のブロックで試すと 40 回が全部「割れていない」になったのは、ノードが指定したブロックを見ていないから。
- 測定（tools/rpc_quick.py、Multicall3 の getBlockNumber() を 0x3294c49 で）：
| ノード | 答え |
|---|---|
| rpc.hyperliquid.xyz（中継の hyperevm_pub0） | 0x3414d7b＝**今のブロック** |
| hyperliquid-rpc.publicnode.com（hyperevm_pn1） | 指定したブロックのとおり（0x3294c72・0x32902c6 など 5 点） |
- 害：エラーにならないので気づけない。サーバーの「何ブロック前から清算できたか」（bots/u_liq_missed）も、HyperEVM では公式ノードに当たった回が間違う。

## 直し
| 場所 | 前 | 後 |
|---|---|---|
| tools/rpc_quick.py | 過去の読みも公式ノードに聞く | 過去の状態の読み（eth_call など 6 つ）は聞かない。ほかに無ければエラー |
| 中継（quantdesk/agentdesk/rpc_relay.py） | 同じ | 最新から 3 ブロックより前の状態の読みは回さない。最新の読みは今までどおり |

| 同じ試算 | 前 | 後 |
|---|---|---|
| Felix の 8 件、1 ブロック前 | 8 件とも「割れていない」 | 7 件が「清算できる」 |

- HyperLend（本番の fb_liq_hyperlend_hyperevm の市場）も 12-05 の 38 件を正しいノードで測り直した。返済 100 ドルを超えるもので 1 ブロック前に割れていたのは 5 件だけ、長くて 2〜4 ブロック。**「同じブロックの速さ勝負」という今までの結論は変わらない。**
- 代わりに悪くなること：HyperEVM の過去の読みは hyperevm_pn1（毎秒 3 回）だけになり、混めば断りが増える。
- 次に見る数字：relay_stats の denied_by の research:hyperevm・paper:hyperevm。
