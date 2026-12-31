# 有料の速い口（RPC）で最速を狙うと、いくらかかり、元が取れるか（2026-12-31）

**結論：いま月額で契約するものは無い。** 月 49 ドルの口で、1 年で元が取れる見込みは 約 13%。月 198 ドル以上は 0〜4%。本気で最速を狙う形（月 480〜1,200 ドル）は 約 10〜20%。
払ってよい候補は「使った分だけ」の 2 つで、どちらも、無料の口より速いと自分たちで測れた後だけ。先に費用 0 の直しを入れる方が、増える見込みが大きい。

（オーナーの質問：「最速を狙う場合の有料 rpc とその金額、またその場合元が取れるかどうかを調べて。あと Alchemy に限らずで」。申し込み・支払いはオーナーだけが行う。道具の費用と見込みの比べで、投資の助言ではない）

## 1. 値段と、元が取れる見込み
値段は 12-31 に公式のページで確かめた。増える額と確率は、1 年を 2 万回まねた計算（置いた数しだいの目安。かっこは厳しめ〜甘め）。

| 案 | 月いくら（ドル） | どこが速くなるか | 月の増え（平均・ドル） | 1 年で元が取れる | 判断 |
|---|---|---|---|---|---|
| **最速の形**：自分だけのノード＋手元の計算＋作り手へ直接の送信 | 480〜1,200 | Polygon | 311（うち 約 97 は費用 0 で取れる分） | 10%（4〜23）。480 で済めば 約 20% | 買わない。無料の試用で測るまで |
| PublicNode の専用ノード（Polygon） | 480（年の前払いなら 360） | Polygon 20〜75 ms（推定） | 41 | 0〜1%（0〜10） | 買わない |
| 自前のノード（OVH バージニア） | 682＋設定料 325 | 同上 | 44 | 0%（0〜2） | 買わない |
| GetBlock の専用ノード | 999 | 同上 | 41 | 0%（0〜1） | 買わない |
| Chainstack の定額 | 198 | Polygon。測った記録なし | 30 | 1%（0〜8） | 買わない |
| QuickNode Build | 49（年払いなら 34） | Polygon の「入る前の取引」が早く見える。有料の口は未測定 | 22 | 13%（3〜34） | 買わない。1 か月の無料試用で測る値打ちはある |
| **Alchemy の従量**（上限を月 20 に設定） | 約 13（使った分だけ） | 無料の鍵で Polygon −11 ms・Arbitrum −43 ms。有料でさらに速くなる証拠は無い | 25 | 48%（26〜70） | 条件つき |
| **bloXroute の Polygon 送信**（1 件ごと） | 約 7（入った取引 0.24、入らない取引 0.06） | Polygon の送信。未測定 | 測る前 24・速いと測れた時 72 | 測る前 26%（12〜46）・測れた後 76%（58〜92） | 条件つき |
| Polygon 公式の Private Mempool | 値段は非公開 | 「選ばれた作り手へ直接」と公式に書いてあるのはここだけ | 53 | 月 20 なら 34%（16〜57） | 値段を聞く値打ちはある |
| Arbitrum の公式の有料配信（Fast Feed） | 510 から（1 日 17） | Arbitrum 60〜250 ms（推定） | 10 | 0% | 買わない |
| BlockRazor の Base 送信 | 1,000（1 日 100） | Base | 1 | 0% | 買わない |

## 2. なぜ元が取れにくいか
- 速さで増えるお金は、ほぼ年に数日の急落の日だけ。静かな日の Polygon は、2 人の相手が値段の更新の 0〜3 ミリ秒後に並んで、額の 91% を取っている（月 約 2,700 ドルの市場）。10 ミリ秒まで縮めても、うちの見込みはほぼ 0。
- 送る直前の試算（17〜20 ms）と署名（13 ms）があるので、いまの決まりのままでは 0〜3 ミリ秒には入れない。
- 有料にして縮むと言える証拠は 0〜11 ミリ秒分しか無い（それも無料の鍵で測った値）。
- 年 25% の見込みで、Aave の競り（SVR）が Polygon にも入る。入ると Polygon の増えはほぼ 0 になるので、年払いはしない。

**買ってよい線**（Polygon で、無料の口より何ミリ秒早く着くと測れたら）：月 20 ドルまでなら 40 ms、月 49 ドルなら 100 ms。月 198 ドル以上は、100 ms 縮んでも合わない。

## 3. Base は、無料の仕組みがいちばん速い
Base には、登録も鍵も要らない公式の「条件つきの予約送信」がある（[公式の説明](https://docs.base.org/specifications/build-transaction/validity-transactions.md)）。「この値になったら、同じブロックで入れて」と前もって出しておける。有料の口で 0.2 秒縮めるより速い。使い道と額は別のノートに書く。

## 4. 払う前に、費用 0 でできること
| 何 | 見込み（平均・月） | 状態 |
|---|---|---|
| Polygon の「更新が見えたら出す」道を 0.25 → 0.12 秒に | 約 40 ドル | 作っている |
| 手元の計算（ブロックを見てから出すまでの 0.61 秒のうち 0.2〜0.4 秒） | 約 97 ドル（推定） | まだ |
| 署名の口への接続を切らさない（送る係） | 0.06〜0.08 秒 | 作った。確かめている |
| Arbitrum・Base の公式の送信の口を足す・Arbitrum の公式の配信を受ける | 未測定 | 作っている |
| 遅い予備の口へ回さない | Polygon −16 ms | Polygon の直しに入れる |

2 つ（上の 2 行）を合わせると、月に平均 約 136 ドル（真ん中は 66 ドル、急落の無い年はほぼ 0）。

## 5. 試すなら、この順番（どれもオーナーの申し込みが要る。急がない）
1. **Polygon 公式の Fast Confirmations の早期利用**（いまは無料・期間は限られる）。出した取引が入ったかが 約 0.2 秒で分かり、口の速さを測る時計にもなる。https://polygon.technology/blog/fast-confirmations-polygon-chain
2. PublicNode の専用ノードの 72 時間の無料試用。https://www.publicnode.com/dedicated/polygon
3. 1 と 2 で「更新の 10 ミリ秒以内に着く」と見えた時だけ、1 か月借りる。続ける線：値段の更新の後ろの列 14 本（静かな日で 約 10 日分）で 2 回以上取れる。やめる線：14 本で 0 回。

## 6. 分からないこと
- 有料の契約が、うちのサーバーから無料の口より何ミリ秒速いか（測った記録がどこにも無い）。
- うちの取引が、出してから作り手に着くまでの時間。本番の記録は 1 件だけ（12-31 12:50、約 1.1 秒後の組に入って取り消し）。いつもこうなら、読む速さに払っても増えない。
- Polygon のブロックを作る人の場所。ヨーロッパなら、片道 約 40 ms はどの口でも縮まない。
- 実際に取れる割合は、途中まで終わった再現で理想の 27%。計算ではこれに近い割引を使った。残りが終わったら置き換える。

## 出どころ（12-31 に読んだ）
- Alchemy：https://www.alchemy.com/pricing ・https://www.alchemy.com/docs/reference/pay-as-you-go-pricing-faq （使う額の上限を決められる）
- QuickNode：https://www.quicknode.com/pricing ・Chainstack：https://chainstack.com/pricing/ ・https://docs.chainstack.com/docs/unlimited-node
- GetBlock：https://getblock.io/pricing/ ・PublicNode：https://www.publicnode.com/dedicated/polygon
- bloXroute：https://docs.bloxroute.com/polygon/submit-transactions/private-transactions ・BlockRazor：https://docs.blockrazor.io/transaction-submission/transaction-sending/base/eth_sendrawtransaction
- Polygon の Private Mempool：https://polygon.technology/blog/polygon-launches-private-mempool-mev-protection-is-now-a-one-line-integration ・順番の決まり：https://forum.polygon.technology/t/transaction-ordering-change-on-polygon-pos-block-producers/22623
- Arbitrum の Fast Feed：https://docs.arbitrum.io/how-arbitrum-works/priority-gas-auction/fast-feed
