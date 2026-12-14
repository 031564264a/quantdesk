# cx_eth_recipient_forensics（Codex 作り手、2026-12-15 05:46 JST）

## なぜ
plausible の Ethereum 稼ぎ手が反復する Swap を起点に、同じ受取先へ利益を運ぶ別のプールと実行関数を探す。確定取引の資産差分と実測ガスを照合し、小口の利益が繰り返された経路だけを次の模倣候補に残す。

## まねる相手（根拠）
notes/earners/ethereum-0x4313c378.md（u_earner_verify: plausible）。稼ぎ手 0x4313c378cc91ea583c91387b9216e2c03096b27f、Ethereum のプール 0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640、Uniswap V3 swap(address,bool,int256,uint160,bytes) 0x128acb08。ノートで確認された役割は Swap の recipient。外側の実行関数は確定取引から取得する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "sim_ok": false, "sim_net_usd": null, "calldata": {"to": "0x4313c378cc91ea583c91387b9216e2c03096b27f", "selector": "0x4d819a2a", "bytes": 964, "source": "historical_only"}, "mode": "confirmed_receipt_scout", "race": "unknown", "rpc_calls": 10, "checked": 4, "verified": 4, "reasons": {"complex_or_unpriced": 4}, "candidates": [], "latest_tx": {"hash": "0x13795ffb48ad379641d1324b93ddf5d0c29f6ddebfa80122546f48019addfdf5", "block": 

```

# cx_eth_recipient_forensics

## 仮説
ethereum-0x4313c378.md の受取先が使う複数の経路には、ガス後で 0 ドル超〜5 ドルの小口利益が別ブロックでも繰り返されるものがある。ノートの評価は20件中16件プラス。これは本単位の成績には含めない。

## 測定方法
15分ごとに先端から3ブロック戻した位置まで最大80ブロックを調べる。証拠3件を優先し、1回最大4件の確定取引を分解する。V3 Swap の recipient を照合し、外側の宛先・selector・別プールを束ねる。Transfer と Swap の順序、取引位置、資産別の純増減を記録する。

本人が送信者または直接の呼び出し先で、2プールとの入出金を確認できるものに限定する。未知資産、Mint/Burn、清算、WETHの変換、帰属不明の送金を除外する。中継で差分トレースを取得でき、本人と送信者のネイティブ残高差が実測ガスの支払いと一致した場合に限り、取引時点の価格で純増を評価する。ガスは残高差に含めて1回だけ控除する。

## 前後比較
導入前は本単位の解析0件、確認済み小口経路0件。導入後24時間で checked、verified、small_surplus、異なる2ブロック以上で反復した経路数、trace_or_price_unavailable、sampled_out、RPC回数を比較する。利益のある資産差分を先に絞るため、候補の標本から全取引の勝率は推定しない。

## 判定上の制約
確定履歴を解析する scout。本人と送信者の経済的な帰属、歪みの原因、競合数、再現可能な自前の呼び出しは未確認。過去の calldata は要約のみで再実行しない。機会と推定純益は0、sim_ok は false、sim_net_usd は null、競争結果は unknown に固定する。1A の実績には数えない。中継が差分トレースを提供しない場合は利益を計上せず、その件数を残す。提示材料のみで作成し、試運転は未実施。
