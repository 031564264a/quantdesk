# ds_scout_uniswap_v4_earners（DeepSeek 作り手、2026-12-14 21:01 JST、new_scout）

## なぜ
Uniswap V4 PoolManager（0x000000000004444c5dc75cb358380d2e3de08a90）の Swap ログから送信者を起点に receipt の ERC20 two-sided 純増と実測ガスを集計し、20 件以上貯まった相手だけをプラス率付きで earners に出す scout を作る。既存の earner scout は V2/V3 と CoW が中心で V4 の Swap を見るものがなく、bot-tx-forensics の型で新しい稼ぎ手を探せる。

## まねる相手（根拠）
scout のため根拠ノートの代わりにイベントを記載：Uniswap V4 PoolManager 0x000000000004444c5dc75cb358380d2e3de08a90 の Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)。補助根拠として notes/earners/ethereum-0x5b43453f.md の top_peers に同 PoolManager が現れている。

## 試運転の結果
```
{"errors": 0, "opportunities": 0, "est_net_usd": 0.0, "positive": 0, "two_sided": 0, "one_sided": 6, "dust": 0, "swaps_seen": 2325, "chains_ok": 3, "earners_count": 0, "earners": []}

```

# ds_scout_uniswap_v4_earners（2026-12-14）

## 仮説
- Uniswap V4 の PoolManager（0x000000000004444c5dc75cB358380D2e3dE08A90）を呼ぶ Swap 取引の送信者（EOA）には、V2/V3 と同様に two-sided の裁定・流動性供給の収穫で反復して利益を出す主体がいる。
- 根拠：notes/earners/ethereum-0x5b43453f.md の top_peers に PoolManager（0x000000000004444c5dc75cB358380D2e3dE08A90）が現れている。既存の earner scout は V2/V3 と CoW が中心で、V4 の Swap を対象にしたものがない（ds_scout_dex_swap_* は WETH/USDC だけの足し算で停止済み）。

## 方法（bot-tx-forensics の型）
1. 起点：PoolManager の Swap ログ（topic = keccak("Swap(bytes32,address,int128,int128,uint160,uint128,int24,uint24)")）。
2. 束ねる：ログの transactionHash から tx と receipt を取り、送信者（from）を 1 主体とみなす。
3. 当たりを抜く：receipt の ERC20 Transfer ログで、送信者の address が from または to のものだけを足し引きして純増を出す（two-sided のみ。片側・0.05 ドル未満は除外）。
4. 価格：api.llama.fi（coins.llama.fi/prices/current）の実価格、decimals は eth_call の decimals() をキャッシュ。ガスは receipt の gasUsed×effectiveGasPrice（L2 は l1Fee を加算）×ETH 実価格。
5. 再現性：同じ送信者で 20 件以上貯まったものだけを earners に出す（判定役の指示 3）。累積は state に保持し、1 回の step は 3 チェーン×最大 6 tx に絞る。

## 前後で比べる指標
| 指標 | 前（この単位なし） | 後 |
|---|---|---|
| earners_count | 0 | 1 以上 |
| two_sided | — | 3 チェーン合計で毎回 > 0 |
| chains_ok | — | 3 |
| errors | — | 0 に近い |
| 上位の positive_share | — | 0.6 以上 |

## 結論の見込み
- V4 の取引量はまだ小さいので、20 件の累積に複数 step かかる。数時間動かして earners が出なければ、V4 の対象チェーンを広げるか、window を広げる（今は ethereum 300 / base 4000 / arbitrum 5000 ブロック）。
- うまく出た場合は、その送信者の tx を bot-tx-forensics の手順 4（1 本ずつ分解）で読み、notes/earners/ に手口を書く。

## やらないこと
- 署名・送信・割り込み（フロントラン・サンドイッチ）はしない。research レーンで公開データを読むだけ。
