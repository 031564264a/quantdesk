# cx_base_eurc_venue_scout（Codex 作り手、2026-12-21 08:41 JST）

## なぜ
Base の清算者が EURC を WETH に換金して利益を得た実例を起点に、同じ通貨ペアを別の市場でも売買している稼ぎ手を探します。既存の Moonwell 清算単位との重複を避け、複数のプールを使った実取引の検証に限定します。

## まねる相手（根拠）
notes/sources/nomipoyo.md（cross-venue-split）および u_liq_missed / status/markets.json の comp2_base_0x628ff6。清算者 0x82732709c04c243fb3d744be009748157cad7a45、呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、関数 0x51d1ebd6。換金先 0xb57bdfdb5fe848f999b45a868131a50b2ebe1755 の swap(address,bool,int256,uint160,bytes)。証拠 0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896、0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1。清算者による別市場との往復裁定は未確認であり、今回の調査対象とする。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "latest": {"sim_ok": false, "sim_net_usd": null, "calldata": null, "mode": "scout", "race": "unknown", "findings": [], "block": 73098653, "last_error": "HTTPConnectionPool(host='127.0.0.1', port=8545): Read timed out. (read timeout=3)", "rpc_calls": 3, "elapsed_sec": 3.755}}

```

# Base EURC/WETH の別市場調査

## 仮説

u_liq_missed の comp2_base_0x628ff6 は24時間に清算4件、清算者1人、市場純益0.04ドル。証拠2件では同じV3プールでEURCをWETHへ換金した。うち1件は335843単位のEURCから231036598399817単位のWETHを受け取った。この市場を利用する別市場間の往復取引に、繰り返し利益を得る主体がいるか調べる。

## 測定方法

初回に中継から証拠取引の清算イベント、交換数量、プールの両トークン、decimalsを照合する。以後15分ごとに確定待ち6ブロックを置き、対象プールのSwapから最大6取引の受領書を調べる。別プールとの逆方向の交換がある場合に、送信者と呼び出し先を合算したERC20増減、実測ガス、L1費用、関数、交換順序を記録する。単純な2プール往復でWETH以外の純増減がなく、費用控除後にWETHが増えたものを調査候補とする。内部送金や第三者への収益分配は未確認のため、候補を検証済み利益に含めない。

## 前後の比較

導入前の根拠は清算2取引、確認済み別市場往復0件。当単位の実測値は未取得。導入後24時間ごとに調査受領書数、別市場往復件数、費用控除後の候補数、同一主体の再現回数、RPC回数、errors、調査待ちから除外した件数を比較する。中継の負荷を考慮し1回28呼び出し以内とする。

## 判定の範囲

今回の成果物は許可されたcross-venue-splitの稼ぎ手探索用scout。清算者のフラッシュ利用は確認材料にあるが、往復裁定の実績は未確認。実行用の契約とintentsは含めず、positiveと推定純益を常に0とする。提示材料だけで作成し、RPC照合、コード実行、既存単位の実装との重複確認は未実施。
