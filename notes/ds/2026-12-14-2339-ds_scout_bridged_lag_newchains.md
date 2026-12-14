# ds_scout_bridged_lag_newchains（DeepSeek 作り手、2026-12-14 23:39 JST、new_scout）

## なぜ
ブリッジで 1:1 に作られる資産（USDC.e 等）の薄いプールが本拠地の価格からずれた約定を繰り返すアドレスを拾う scout を作る（型 bridged-asset-lag、notes/sources/nomipoyo.md）。notes/earners には清算・スワップの記録しか無く、この型で稼ぐ主体の記録が 0 件なので、linea・celo・gnosis・mantle・sonic・unichain・scroll・zksync を対象に先に作る。

## まねる相手（根拠）
scout のため why に記載：型の出典は notes/sources/nomipoyo.md（bridged-asset-lag、実在の稼ぎ手の記事）。既存の notes/earners にはこの型の稼ぎ手の記録なし。参考：unichain-0x2ab62fc2.md（plausible、Swap 反復）を将来 follow→copyable でまねる。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0, "positive": 0, "errors": 0, "earners": [], "earners_count": 0, "pairs_seen": 175, "lags": [], "swaps_priced": 0, "chains": [], "sec": 0.94}

```

# ds_scout_bridged_lag_newchains（scout、2026-12-14 作成）

## 仮説（型: bridged-asset-lag、notes/sources/nomipoyo.md）
ブリッジで 1:1 に作られる資産（USDC.e / USDT.e / WETH.e など）の薄いプールは、本拠地の価格からずれた約定を出す。そのずれで繰り返し利益を出しているアドレスが存在し、同じ送信者が 2 回以上・1 回平均 0.05 ドル以上なら、まねる価値のある稼ぎ手として notes/earners に残せる。notes/earners にはこの型の稼ぎ手の記録が 0 件なので先に作る。

## 測定方法
- 本拠地の価格：dexscreener の search で同じシンボル（USDC.e / USDT.e / WETH.e / USDC / USDT / WETH）のペアを取り、主要チェーン（ethereum/base/arbitrum/optimism/polygon/bsc/avalanche）の流動性 20 万ドル以上の priceUsd の中央値。
- 対象：薄いチェーン（linea/celo/gnosis/mantle/sonic/unichain/scroll/zksync）で、流動性 2 万ドル以上・ずれ 1%〜40%・クォートが USD 系/ラップドネイティブのペア（最大 5）。
- 各ペアの直近 4,000 ブロックの Swap（V2 / V3 / Solidly の topic0 を keccak で算出）を中継 research レーンで読む。実行価格＝クォート量×クォートの USD 価格（priceUsd / priceNative）÷ベース量。買いは (本拠地価格−実行価格)×量、売りは (実行価格−本拠地価格)×量。
- ガスは eth_gasPrice × 16 万ガス × ネイティブの USD 価格（coins.llama.fi）を引く。送信者は tx.from（中継で 1 件ずつ、1 回 40 件まで）。
- earners に書く条件：同じアドレスが 2 回以上、証拠 tx 2 件以上、平均純益 0.05 ドル以上、ずれの方向と売買の向きが利益になる取引だけを合計。

## 結論の見込み
- 1% を超えるずれは、流動性が薄い新チェーンや、ブリッジ直後で在庫が偏ったプールに限られる見込み。1 件の利益は 0.05〜1 ドル級で、件数は少ない。
- earners に入れば u_earner_verify が receipt で確かめ、copyable になれば「価格差×量−ブリッジ往復費−swap 手数料−ガス」を測る単位を別チェーンへ広げる根拠になる（新規単位は copyable が出るまで作らない）。

## 前後で比べる指標
- 作成前：この型の scout 0 件、notes/earners のブリッジ資産の稼ぎ手 0 件。
- 作成後：candidates（ずれ 1% 以上のペア数）、swaps_priced、earners_count（証拠 2 件以上）、est_net_usd 合計、errors。
- 良い印：3 回の実行で earners が 1 件以上（evidence_tx 2 件以上・平均 0.05 ドル以上）。悪い印：3 回連続で candidates 0 または earners 0、errors が呼び出しの半分以上。
