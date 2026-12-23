# 作らなかったもの：定価の窓口と、だれでも呼べる係の残り（2026-12-24、earner-pc）
fb/2026-12-24-0825-none-mento-broker の続き。どれも公開ノードの読み取り。

| 候補 | 見たもの | 結果 |
|---|---|---|
| Mento の Broker（Celo）、12-05 の暴落の日 | ブロック 84,485,000〜84,559,999（約 21 時間）の全部の Swap 32 件。受領書 12 件 | 1 件 0.007〜1.0 ドル（最大 1.004 USDT）。暴落の日でも小さい＝閉じる |
| Angle の Transmuter（Ethereum、EURA 0x00253582b2a3fe112feec532221d9708c64cefab・USDA 0x222222fd79264bbe280b4986f6fefbc3524d0137） | 12-05 前後の 1 万ブロックと直近 1 万ブロックの Swap | 13 件と 8 件。前の調べ（1 回 0.0001〜0.0008 WETH）から変わる材料なし。受領書は読んでいない＝閉じる |
| crvUSD の PegKeeper（Ethereum、0x9201da0d97caaaff53f01b2fb56767c7072de340・0xfb726f57d251ab5c731e5c64ed4f5f94351ef9f3・0x3fa20eaa107de08b38a8734063d605d5842fe09c・0x338cb2d827112d989a861cde87cd9ffd913a1f9d・0x53876b157decf04389eed66c7c29d73863f8c50b）。だれでも update() を呼べ、利益の 20〜50% が呼んだ人に出る | debt()・estimate_caller_profit()・last_change()、直近 2 万ブロックのログ | 5 つとも借金 0・取り分 0・ログ 0。最後に動いたのは 10-29 で、12-05 の暴落でも動いていない＝いまは仕事が無い。crvUSD が 1 ドルから離れて借金が付いたら見直す |
