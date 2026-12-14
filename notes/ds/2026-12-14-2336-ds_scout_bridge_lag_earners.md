# ds_scout_bridge_lag_earners（DeepSeek 作り手、2026-12-14 23:36 JST、new_scout）

## なぜ
判定役が「copyable が出るまで新規の bot は作らない」としているため、新規 bot ではなく、試験中の bridged-asset-lag 型（notes/sources/nomipoyo.md）で稼いでいる相手を探す scout を作る。research レーンでブリッジ資産の mint（Transfer from 0x0）と薄いプールの Swap を読み、本拠地価格とのずれを取っているリピート送信者を notes/earners 用に返す。

## まねる相手（根拠）
scout のため why に記載：型の出典 notes/sources/nomipoyo.md（bridged-asset-lag）。既存の稼ぎ手記録 notes/earners/unichain-0x2ab62fc2.md（呼び出し先 0x4c000bd9…、Swap V2/V3 のリピート送信者）。読むイベントは research レーンの Transfer(from=0x0) と Swap（V2 0xd78ad95f… / V3 0xc42079f9…）、価格・流動性は api.dexscreener.com。

## 試運転の結果
```
{"earners": [], "earners_count": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "lags": [], "tokens_scanned": 14, "swaps_seen": 0, "chains_ok": 3}

```

# ds_scout_bridge_lag_earners（bridged-asset-lag 型の scout、2026-12-14）

## 仮説
- ブリッジで 1:1 に mint される資産（WETH/USDC 等）は、新しいチェーン（ink・soneium・plasma）の薄いプールで本拠地の価格から 1〜30% ずれたまま放置されることがある（notes/sources/nomipoyo.md の型）。
- そのずれを繰り返し取っているアドレス（プールの Swap の受け取り手。ルーターが多いので topics[2] を優先）が稼ぎ手で、notes/earners に書ける候補になる。

## 測定方法
- research レーンの eth_getLogs で直近 1800 ブロックの Transfer(from=0x0) を読み、mint 回数の多いトークン上位 6 個を選ぶ。
- dexscreener（api.dexscreener.com）で対象チェーンの最大流動性プール（$20k 以上）の価格を取り、同じシンボルの本拠地（他チェーン、流動性 $100k 以上）の価格と比べる。ずれが 1〜30% のプールだけを残す（30% 超は偽トークン・デペッグとして捨てる）。
- 残ったプールの直近 600 ブロックの Swap（V2 0xd78ad95f… / V3 0xc42079f9…）を読み、ずれを縮める方向（安い側なら buy、高い側なら sell）の取引だけを集計する。
- 1 取引の推定純益 = 数量×本拠地価格×|ずれ| − 数量×本拠地価格×(swap 0.6% + ブリッジ往復 0.2%) − ブリッジ定額 $0.30 − 実測ガス（eth_gasPrice×160k×WETH 実価格）。1 件 $0.05 以上・同じアドレスで 2 回以上のものだけを earner として返す（24 時間にスケール）。
- token0() と decimals() はオンチェーンで確認し、取引量は流動性で上限を切る。

## 結論の見込み
- ずれ自体（lags）は出る見込みが高い。earner は「ずれが往復費用を上回る大きさで、繰り返し取れている」場合だけ出る。ブリッジの実際の着金時間・手数料は型の落とし穴なので、この推定は上振れしやすい（u_earner_verify で receipt 検証する前提）。
- 偽トークン対策として |ずれ| を 30% 以下に制限しているが、シンボル一致だけの本拠地比較なので、それでも偽物は混ざりうる。

## 前後で比べる指標
- 変更前：ink・soneium・plasma の earner 記録は notes/earners に 0 件。既存の ds_scout_bridge_mint_lag は unichain・sonic・mantle の mint トークン・プールの列挙で、earners は 0。
- 変更後：opportunities（ずれたプール数）、earners_count、est_net_usd、errors、chains_ok、relay_stats の ds_scout_bridge_lag_earners の RPC 回数。
- 良い印：earners_count >= 1、またはずれたプールが 3 件以上。悪い印：3 回連続で earners 0 かつずれ 0、または errors が呼び出しの半分超。

