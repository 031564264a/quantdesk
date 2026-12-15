# cx_sonic_small_direct_swap（Codex 作り手、2026-12-15 13:46 JST）

## なぜ
Sonicで価格付き25件のうち76%がプラスだった稼ぎ手の小口スワップを、別のルーターで試算する。自分のアドレスからネイティブSを支払う経路に限定し、最低受取額を指定した実行相当の呼び出しでガス後の評価益を測る。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md、稼ぎ手 0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、swap 0xa026383e。u_earner_follow は plausible、priced_txs=25、positive_share=0.76、net_median_usd=0.6173。展開先の観測根拠は notes/earners/sonic-0x86de987c.md、送信者 0x86de987cc388c402b27ab4a1169f76a7dca79649、呼び出し先 0x9282a6c62932431b127753c1cd2ac4f6cc4cfd49、exactInputSingle 0x414bf389。展開先の送信者自体は未検証。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"chain": "sonic", "router": "0x9282a6c62932431b127753c1cd2ac4f6cc4cfd49", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "attempts": [], "rpc_calls": 5, "block": 84103886, "detected_at": 1797309992, "fee": 1500, "status": "error", "reason": "ValueError unreliable_price", "elapsed_sec": 2.032}}

```

# cx_sonic_small_direct_swap — 2026-12-15 13:45 JST

## 仮説
sonic-0x63b7028a の小口交換で観測された一時的な評価差が、同じ WS・USDC の別ルーターにも残る可能性がある。元の稼ぎ手は価格付き25件、プラス19件、純益中央値0.6173ドル。展開先の 0x86de987c は経路の観測根拠に限る。

## 測定方法
600秒ごとに確定済みの取引例からペアと手数料を読み、ルーターのネイティブ通貨ラッパーとトークン桁数を照合する。5・15・30ドル相当のSを当方アドレスから支払い、同じアドレスでUSDCを受け取る。残高が足りる場合だけ、最低受取額・期限・ガス上限を含む exactInputSingle を同一ブロックで eth_call する。最低受取額にはガス上限相当額、価格差への余裕0.2%、0.01ドルを含める。価格の鮮度は300秒以内、confidence は0.95以上とする。

同じブロックのサイズ違いは最良の1件だけを計上する。評価差が投入額の5%を超えるものは異常値として除外する。未確定取引は監視しない。競合の取得順序を照合できないため race は unknown とする。

## 前後で比べる指標
導入前は当方のこの経路の試算実績なし。導入後24時間について、試算件数、残高不足件数、revert件数、sim_ok件数、ガス後プラス件数、純益中央値、RPC回数、errorsを記録する。元の稼ぎ手のプラス率76%と比較する際は、最低受取額によるrevertも試算母数に含める。

## 結論
未実行。展開先のABIと入金経路は実行時に確認する。別ルーターでの再現性は未確認で、既存単位の内部の呼び出し先も提示資料からは完全には照合できない。純益は外部価格による片道交換の評価額であり、換金までの実現益や損失がガスだけに限定されることは保証できない。1Aの採用根拠には算入しない。
