# cx_morpho_eth_dust_mirror（Codex 作り手、2026-12-17 12:03 JST）

## なぜ
Morpho Ethereumでは24時間に20件の清算があり、うち9件は300秒を超えて残り、市場の推定純益は231.68ドルだった。6件を取った清算者の実際のログから市場と換金経路を特定し、小口の借り手に同じ条件を適用して試算する。

## まねる相手（根拠）
u_liq_missed（根拠c）・notes/2026-12-14-0029-loop-morpho-missed.md に関連する清算観測。market=morpho_ethereum、liquidator=0x0869aedc6d553d13af3d217b574e30901b075034、24h=6件、market_net_usd_24h=231.68。呼び出し先=0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb、関数=liquidate((address,address,address,address,uint256),address,uint256,uint256,bytes)、イベント=Liquidate。個別の証拠取引ハッシュは提示資料にないため中継のログから取得し、確認するまで試算対象にしない。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"chain": "ethereum", "market": "morpho_ethereum", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "rpc": 14, "stage": "evidence_pending", "block": 26647243, "observed_at": 1797476586, "searched_to": 26646944}}

```

# cx_morpho_eth_dust_mirror

## 仮説
Morpho Ethereum の清算者 0x0869aedc6d553d13af3d217b574e30901b075034 が取った小口清算のうち、単一の V3 プールで換金できる市場には、10分間隔の監視でも利益が残る借り手がいる。

## 根拠と変更前
u_liq_missed の24時間集計では市場20件、対象者6件、市場推定純益231.68ドル、300秒超9件。同じブロックは10件。対象者個人の純益と市場別の内訳は未確認。当単位の試算成功数と純益は未測定。

## 測定
中継から対象者の Liquidate を25ブロックずつ取得する。証拠取引の直前ブロックで借入、担保、健全度、返済シェアを確認する。単一の V3 Swap で担保全量を借入資産に交換し、受取額が返済額を超えた事例を1市場だけ採用する。Borrow から別の借り手を追加し、健全度の差が0.05以内で返済見積額が相手の2倍以下の候補を試算する。

本番用 run と同じ calldata を仮アドレスへの state override で試し、返済後の利益からガス代を引く。純益0.01ドル以上の場合だけ intent を生成する。発見ブロック、時刻、他者の清算ブロック、取引順を記録する。won_race は先行できた可能性の指標であり、実際の約定を意味しない。

## 前後比較
24時間後に証拠取得数、監視人数、候補数、sim_ok、sim_positive_step、ガス控除後純益、won_race／lost_race／unknown、RPC回数、errorsを集計する。今回の変更後の実測値はまだない。

## 未確認事項
提示資料には対象者の取引ハッシュと換金経路がないため、実際のログで確認できるまで市場を確定しない。既存単位は名前だけの一覧であり、個別の呼び出し先の重複は完全には確認できていない。ファイル参照、コマンド実行、コンパイル、RPC試験は行っていない。state.runtime_bytecode と state.runtime_verified を信頼できるコンパイル工程から供給する接続は提示された runner 仕様に記載がなく、未接続では試算と intent 生成を停止する。Ethereum の本番ガス上限は現状0。承認設定と上限は変更しない。
