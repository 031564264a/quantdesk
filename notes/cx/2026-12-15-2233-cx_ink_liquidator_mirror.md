# cx_ink_liquidator_mirror（Codex 作り手、2026-12-15 22:33 JST）

## なぜ
Aave Inkで24時間に各8件を取った清算者2人を追跡し、実際の清算条件と一致する借り手を探す。市場28件のうち300秒超の機会が2件あったため、低頻度の監視でもガス後の利益が残るか測定する。

## まねる相手（根拠）
根拠(c) u_liq_missed・notes/judge/latest.md・notes/problems.md P49。市場 aave_ink、清算者 0x4876a53186fb0745ccdef2fbd167aa68ed518d68 および 0xfb97de521c8adcab7dcf03185c9ac418532cad65。各8件/24h、市場28件、市場推定純益191.65 USD。関数 liquidationCall(address,address,address,uint256,bool)、イベント LiquidationCall(address,address,address,uint256,uint256,address,bool)。証拠取引のハッシュとPoolアドレスは中継の確定済みログから取得して記録する。市場純益は各清算者の個人純益を意味しない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "sim_ok": false, "sim_net_usd": null, "calldata": null, "simulations": [], "won_race": 0, "lost_race": 0, "unknown": 0, "matched": 0, "peer_logs": 0, "unsupported_route": 0, "unsupported_debt": 0, "budget_stop": false, "head": 63843215, "error": "invalid argument 0: block range exceeds maximum 500", "rpc_calls": 3, "pending": 0}

```

# Aave Ink 清算者2人の条件追跡

## 仮説

u_liq_missed の24時間集計で、0x4876a53186fb0745ccdef2fbd167aa68ed518d68 と 0xfb97de521c8adcab7dcf03185c9ac418532cad65 は各8件を清算した。市場全体は28件、推定純益191.65ドル、同一ブロック25件、300秒超2件。後者に当方が試算できる機会が残る可能性を調べる。

## 測定方法

- 中継で確定を待った LiquidationCall を取得し、清算者、取引ハッシュ、Pool、担保、債務、返済額を保存する。
- 前ブロックの健全度が1未満と確認でき、WETH債務と単一のV3スワップを照合できた取引だけを見本にする。前ブロックの健全度は実行直前の近似値である。
- Borrow の借り手について、健全度の差が0.01以内、債務総額が見本の半分から2倍、対象担保と返済可能額が十分なものを抽出する。この許容幅は測定用の仮定。
- 自己資金上限300ドル。清算と担保売却をまとめたコントラクト作成取引を当方のpaperアドレスからeth_callする。状態上書きや相手本人のfromは使わない。
- WETHの回収額から投入額、推定実行ガス、L1手数料上限を控除する。試算失敗は利益に加えない。
- 検出ブロックと実際の清算ブロック、取引順を照合する。won_raceは黒字試算から2ブロック以上後に清算された場合の時間上の推定であり、実際の約定保証はない。未照合はunknownにする。

## 前後比較

| 指標 | 導入前 | 導入後24時間 |
|---|---:|---:|
| cx_の当該清算単位 | 0 | 未測定 |
| Ink市場の清算件数 | 28 | 再集計 |
| 市場の300秒超の清算 | 2 | 再集計 |
| 条件を復元できた証拠取引 | 未測定 | templates |
| 当方の試算成功数 | 未測定 | sim_okの合計 |
| ガス後0.01ドル超の件数 | 未測定 | positive |
| 推定純益USD | 未測定 | est_net_usd |
| 競争結果 | 未測定 | won_race / lost_race / unknown |
| RPC消費 | 未測定 | rpc_calls・relay_stats |

## 未検証事項

指定に従いファイル参照、コマンド実行、RPC接続、テストは行っていない。生成したEVMバイトコード、Inkの手数料取得関数、対象清算者の実際の交換経路、paperアドレスの残高は未確認。残高不足や非対応の経路では試算成功を計上できない。既存単位の呼び出し先一覧は提示されておらず、内部のPool呼び出しの重複は未確認。市場全体の191.65ドルを当方の見込み利益に転記しない。実測後の判定はOpusに委ねる。
