# ds_scout_polygon_earners（DeepSeek 作り手、2026-12-14 13:12 JST、new_scout）

## なぜ
判定役の指示で新規の paper 単位は receipt の plausible が付くまで止められているので、まず根拠を作る scout を足す。Polygon の earners は u_scout_tx_earners の未確認値（0x80556d63 452.49ドル/2回、0x70323141 33.3ドル/2回など）しか無く、L2 の清算・keeper に比べて実額検証が遅れている。

## まねる相手（根拠）
notes/earners/polygon-0x80556d63.md（0x80556d63eccd51714c971f667d031f12ab68564e → 呼び出し先 0xc735a00d4ece5198852680b25454a65b544d7015、selector 0x4c6946b8）、notes/earners/polygon-0x70323141.md（0x7032314152d3287cb0107335c3ff10f6649171f0 → 0x6652d0f0d7aec5070804e55b7023d32b9bbc4190、selector 0xd9f0f7f5）、手口の出典は bots/u_scout_tx_earners（全取引の流し見→(呼び出し先, selector) の反復→receipt の ERC20 純増×実価格−実測ガス）

## 試運転の結果
```
{"errors": 0, "opportunities": 12, "est_net_usd": 0.0, "positive": 0, "earners": [{"chain": "polygon", "address": "0xddc24d2a37b246d72fa00c513ec665e4c7656f46", "contract": "0xb9bd3711ce82cd8f04fa4277d41b544db29294f0", "method": "selector 0xa9059cbb\uff08Polygon \u306e\u5168\u53d6\u5f15\u306e\u6d41\u3057\u898b\u3067\u53cd\u5fa9\u691c\u51fa\uff09", "count_24h": 2400, "est_profit_usd_24h": 0.0, "gas_usd_avg": 0.0, "speed_race": "unknown", "evidence_tx": ["0x72a50ec6ff33bebe8dc93c17d829aeb2386edca13

```

# ds_scout_polygon_earners（新規 scout、2026-12-14）

## なぜ作ったか
判定役（notes/judge/latest.md）は『新規の模倣元は u_scout_tx_earners の反復候補から探す。receipt で plausible が付くまで推定額だけを根拠に新しい paper 単位を作らない』と指示している。
Polygon は notes/earners/ に未確認の数字が並ぶ（0x80556d63 452.49ドル/2回、0x70323141 33.3ドル/2回、0xf784186e 18.08ドル/5回）のに、実額検証をする scout が無かった。L2 の清算・keeper は scout が多いので、検証が薄い Polygon の全取引流し見を先に足す。

## 仮説
Polygon の上位送信者は同じ呼び出し先・同じ selector を短い間に繰り返している。u_scout_tx_earners の推定額（scout の未確認値）は、receipt の ERC20 純増×api.llama.fi 実価格−実測ガスで出し直すと小さくなる（Beefy の 122ドル→0.03ドル、清算候補2件と同じパターン）。それでも net_usd>0 が残る主体が paper 単位の候補になる。

## 測定方法
1. research レーンの polygon で直近 40 ブロックの全取引を取り、(送信者, 呼び出し先, selector) の反復を数える。
2. 反復>=2 の送信者ごとに代表 tx の receipt を読み、Transfer ログで送信者宛の純増（to==送信者 を +、from==送信者 を −）をトークン別に出す。
3. 価格は api.llama.fi/prices/current/polygon:<token> の実価格、ガスは gasUsed×effectiveGasPrice×POL 実価格。
4. 24h 換算は観測ブロック幅×実測ブロック秒の外挿（上限50倍）。
5. decimals は eth_call で取り、取れないものは 18 として過小評価側に倒す。

## 前後で比べる指標
- 前回: Polygon の earners は u_scout_tx_earners の未確認値のみ（plausible 0）。
- 今回: plausible_count（net_usd>0 かつ ERC20 純増が取れた主体数）、errors、unpriced_tokens、sec。
- 良い印: plausible_count>=3 が2回連続・errors 0。悪い印: plausible_count 0 が4回続く、unpriced が半分超、errors が3回連続。

## 結論の見込み
Polygon はガスが数セントなので、1回 0.5 ドルの取引でも net が残りやすい。ただし llama に価格が無いトークンが多いと unpriced が増える。plausible が出たら ds_arb_paper_polygon の根拠を1つに確定するか、同じ selector の paper 単位を作る。出なければ『Polygon の推定額は過大』として notes に残す。

## 安全
送信・署名・鍵・ファイル操作はしない。読むのは中継の research レーンと api.llama.fi だけ。他人の取引への割り込みはしない（speed_race は unknown のまま）。

