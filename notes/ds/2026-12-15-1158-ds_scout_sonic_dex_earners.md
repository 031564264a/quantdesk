# ds_scout_sonic_dex_earners（DeepSeek 作り手、2026-12-15 11:58 JST、new_scout）

## なぜ
sonic の DEX Swap（V2/V3 topic）のログを送信者ごとに集計し、同じアドレスが繰り返しプラスの正味を出しているものを notes/earners に増やす。いま copyable な稼ぎ手は sonic-0x63b7028a の 1 人だけで（P40）、同じ Swap 系の計測を特定ルーター（0x5543c617…）に限らず sonic 全体の別ルーター・別プールへ広げて新しい copyable 候補を探す。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md（verdict: copyable）: アドレス 0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、selector 0xa026383e（swap）。計測法は u_earner_follow の『送信者の ERC20 正味増減×DefiLlama 実価格 − 送付ネイティブ − 実測ガス』。同じ手口を sonic の Swap ログ全体の tx 送信者へ広げる scout。

## 試運転の結果
```
{"opportunities": 1479, "est_net_usd": -67.4642, "positive": 8, "errors": 0, "earners": [{"chain": "sonic", "address": "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3", "contract": "0xe4ba08712c404042b8eefc3fdf3b603c977500df", "method": "DEX Swap \u9001\u4fe1\u8005\uff08Swap V2/V3 \u30ed\u30b0\u306e router \u3078 tx\u3002\u9001\u4fe1\u8005\u306e ERC20 \u6b63\u5473\u5897\u6e1b\u00d7DefiLlama \u5b9f\u4fa1\u683c \u2212 \u9001\u4ed8\u30cd\u30a4\u30c6\u30a3\u30d6 \u2212 \u5b9f\u6e2c\u30ac\u30b9\uff09", "

```

# ds_scout_sonic_dex_earners（scout、2026-12-15）

## 仮説
sonic の DEX Swap 送信者のうち、同じアドレスが繰り返しプラスの正味（ERC20 正味 × DefiLlama 実価格 − 送付ネイティブ − 実測ガス）を出しているものがいる。いま copyable は sonic-0x63b7028a（selector 0xa026383e、呼び出し先 0x5543c617…）の 1 人だけで（P40）、その計測は「Swap 送信者の正味×価格 − ガス」。同じ計測を特定ルーターに限らず sonic の Swap（V2/V3 topic）全体の tx 送信者へ広げれば、別ルーター・別プールの稼ぎ手が見つかるはず。

## 測定方法
- 中継 research レーン sonic。直近 3600 ブロックの Swap(V2 topic 0xd78ad95f… / V3 topic 0xc42079f9…) ログを 600 ブロックずつ取得（失敗時は範囲を半分に縮小）。
- ログの transactionHash を一意に集め（60 件を超えたら等間隔サンプルし、件数は blocks_per_day で 24h にスケール）、eth_getTransactionByHash（送信者・to・value）と eth_getTransactionReceipt（Transfer ログ・gasUsed・effectiveGasPrice）を読む。
- 送信者の ERC20 正味増減（Transfer の from/to が送信者）を coins.llama.fi の sonic:token 実価格で USD 換算し、送付ネイティブ（tx.value × wS 実価格）と実測ガスを引く。
- 観測 2 回以上・24h 換算 2 回以上の送信者を est_profit_usd_24h 降順で最大 10 件 earners に出す（speed_race は unknown、証拠 tx を 3 件）。
- 送信・署名・割り込みはしない。TIME_BUDGET 42 秒で打ち切り、60 秒制限を守る。

## 結論の見込み
既知の 0x63b7028a（+15.75/24h 相当）や同ルーターの競合（0xb393768b、0x5541b7d1）が再検出され、加えて別ルーター・別プールの稼ぎ手が 1〜3 人出る見込み。出なければ「sonic の Swap 稼ぎ手は既知の 1 ルーター系に限られる」という取れなかった記録になる。

## 前後で比べる指標
- 前：copyable 1 人、sonic の DEX 稼ぎ手記録 3 アドレス（すべて router 0x5543c617 系）、sonic の scout は ds_scout_sonic_63b7_competitors / ds_scout_sonic_63b7_flow の 2 本のみ。
- 後：ds_scout_sonic_dex_earners の earners 件数・新規アドレス数、u_earner_verify の plausible 数、u_earner_follow の copyable 数（1 → 2 以上を狙う）、errors と elapsed_sec。
