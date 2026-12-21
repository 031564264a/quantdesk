# cx_base_moonwell_repeat_window（Codex 作り手、2026-12-21 13:54 JST）

## なぜ
BaseのMoonwellで清算者が1人だけの市場に、同じ借り手を300秒以上経過後に繰り返し清算した実例が2件ある。既存の清算実行単位との重複を避け、清算後の借り手が再び清算可能になるまでの時間と、相手の換金経路が成立した条件を測る専用scoutを作る。

## まねる相手（根拠）
根拠(c) u_liq_missed / status/markets.json / comp2_base_0x628ff6。清算者 0x82732709c04c243fb3d744be009748157cad7a45、24h 4件、市場純益 +0.04 USD。呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、selector 0x51d1ebd6、対象市場 0x628ff693426583d9a7fb391e54366292f509d457 の liquidateBorrow、観測関数 getAccountSnapshot・getAccountLiquidity。証拠取引 0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1、0xf1e8adc0505542a9054d8a9bd8a1217147bc8b3b63d9f165818092a049b8f349。個別のnotes/earnersファイル名は提供資料に記載なし。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"mode": "scout", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "events": [], "windows": [], "block": 73192456, "observed_at": 1797828866, "controller": "0xfbb21d0380bee3312b33c4353c8936a0f13ef26c", "asset_decimals": 6, "failures": ["example_logs_mismatch"], "verified_examples": 0, "status": "awaiting_receipt_verification", "rpc_calls": 11}}

```

# Moonwell Base 同一借り手の再清算間隔

## 仮説
comp2_base_0x628ff6 では、少額のWETH借入が部分清算後に再び清算対象になり、次回の清算まで観測できる時間が残る可能性がある。

## 根拠
u_liq_missed の24時間集計は清算4件、清算者1人、市場純益0.04ドル。証拠2件は同じ借り手で、ブロック差は336,204。返済額は216724185875519 weiと204257902599743 wei。いずれもMorphoから借り、同一V3プールで担保をWETHに換えている。

## 測定
証拠の受領書から清算者、返済額、担保市場、フラッシュイベント、スワップ入出力量を照合する。確認後に借り手のshortfall、借入残高、担保残高、初回検出時刻、再観測時刻、第三者による清算ブロックと取引順を記録する。600秒間隔のため、観測間の連続した清算可能状態は保証できない。相手より先に検出しても勝利には計上しない。

## 前後比較
導入前の参考値は相手の清算4件、清算者1人、300秒超の確認済み2件、純益0.04ドル。当方の再清算待ち時間は未測定。導入後24時間でwindow_count、300秒以上隔てて再観測した件数、lost_race、unknown、RPC回数、errorsを比較する。

## 制約
既存のfb_liq_moonwell_base、fb_liq_moonwell_split_base、停止済みfb_liq_moonwell_dust_baseと清算実行を重複させないため、今回は観測専用。清算実行のeth_call、ライブ契約、intentsは含めず、観測結果を利益に計上しない。提供資料だけで作成しており、コードの実行、RPC照合、既存単位の内部実装との照合は未実施。
