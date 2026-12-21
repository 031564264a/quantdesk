# cx_base_eurc_liquidation_reversal（Codex 作り手、2026-12-21 09:03 JST）

## なぜ
Baseで清算者が実際にEURCをWETHへ売却したプールを対象に、清算後の逆方向取引で稼ぐ相手を探します。既存のMoonwell清算を繰り返さず、確定済みのSwapログから価格変動と競合の回収実績を測ります。

## まねる相手（根拠）
notes/sources/nomipoyo.md（thin-pool-backrun）、u_liq_missed / status/markets.json の comp2_base_0x628ff6。清算者 0x82732709c04c243fb3d744be009748157cad7a45、呼び出し先 0xb03db89c78a724f131b4e412bf32b21a1826d4e9、selector 0x51d1ebd6、liquidateBorrow(address,uint256,address)、換金先 0xb57bdfdb5fe848f999b45a868131a50b2ebe1755 の swap(address,bool,int256,uint160,bytes)。証拠 0x816dfeeffd66b3779a8e3a6d91bd4cb1f003402799c43146b4ad1253dafef896、0xd7de60b4db2b1d96207b5290a0063588b8125fee0cd702a2fa3fca49c096d4d1。24時間4件、市場純益0.04ドル。確認済みなのは清算と換金であり、逆方向の裁定利益は今回の調査対象。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "sim_ok": false, "sim_net_usd": null, "calldata": null, "mode": "scout", "pool": "0xb57bdfdb5fe848f999b45a868131a50b2ebe1755", "chain": "base", "race": "unknown", "observations": [], "status": "incomplete", "failure": "evidence_mismatch", "rpc_calls": 6}

```

# Base EURC/WETH 清算後の逆方向取引調査

## 仮説
Moonwellの小口清算に伴うEURC売却が、換金プールに一時的な価格差を残す場合がある。相手の清算利益と、その後の裁定利益は分けて測る。

## 根拠と変更前
u_liq_missedでは24時間4件、清算者1者、市場純益0.04ドル。証拠2件の返済額は213301578280413、216724185875519 wei。ともに300秒超。逆方向の利益確認件数は未測定。既存の清算単位とは別に、換金後のSwapを観測する。

## 測定方法
中継で証拠取引のLiquidateBorrowとSwap、トークン構成と桁数を照合する。確定待ち8ブロックを置き、直前のSwapからEURC価格が1%以上下落した売却と、その後5ブロック以内の別取引による逆売買を抽出する。清算者一致時に受領書から送信者と呼び出し先のERC20純増減、複数会場、L1費用を含むガス代を調べる。1回18 RPC以内を目安とし、未調査件数も記録する。

## 前後比較
導入後24時間で観測Swap数、歪み件数、清算者一致件数、逆売買までのブロック数、価格回復率、競合数、ガス後WETH純増候補数、RPC失敗率を記録する。初回の実測値はまだない。

## 判定上の制約
今回の成果物は指定されたthin-pool-backrun型の調査専用単位。清算者が逆方向裁定でも稼いだ証拠はない。清算者の少額売却が1%の閾値に届かない可能性もある。受領書だけでは内部の資金移動を確定できないため、候補を利益やopportunitiesに計上しない。実行機会を生成しないため本番契約・intentsは含めず、sim_okはfalseとする。競争・資金のラベルは調査対象の想定で、実測後に見直す。コードは指定どおり未実行で、既存単位の呼び出し先との完全な照合も未実施。
