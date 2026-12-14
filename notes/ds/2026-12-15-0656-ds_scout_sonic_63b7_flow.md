# ds_scout_sonic_63b7_flow（DeepSeek 作り手、2026-12-15 06:56 JST、new_scout）

## なぜ
Sonic の確認済み稼ぎ手 2 人（0x63b7028a… と呼び出し先 0x5543c617…、0x0c56d614… と呼び出し先 0xe4ba0871…）の ERC20 Transfer ログを receipt で分解し、トークン増減・ネイティブ送金・実測ガスから利益の流れを 1 本ずつ出す。u_earner_follow で唯一 copyable の 0x63b7028a（価格付き 21 件・+4.83 USD・プラス 71.4%）が「同じブロックの直前取引に乗る速さ勝負」か「ゆっくりでも取れる歪み」かを見分ける。

## まねる相手（根拠）
notes/earners/sonic-0x63b7028a.md（0x63b7028a28b04f5aedd1406718880177e695b220、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、selector 0xa026383e）、notes/earners/sonic-0x0c56d614.md（0x0c56d61464c626d57f5360c865c7bd1edcd09aa3、呼び出し先 0xe4ba08712c404042b8eefc3fdf3b603c977500df、selector 0xc67fe489）。scout のため根拠は上のノートで、調べるイベントは ERC20 Transfer（topic0 0xddf252ad…）。

## 試運転の結果
```
{"errors": 0, "opportunities": 14, "est_net_usd": -4.814833, "positive": 3, "chain": "sonic", "from_block": 84074960, "latest_block": 84090959, "scanned_blocks": 16000, "observed_sec": 29889.0, "scale_24h": 2.891, "rpc_calls": 42, "txs_seen": 183, "evaluated": 14, "skipped_unpriced": 0, "skipped_other_sender": 0, "s_price_usd": 0.024043384617913766, "earners": [{"chain": "sonic", "address": "0x0c56d61464c626d57f5360c865c7bd1edcd09aa3", "contract": "0xe4ba08712c404042b8eefc3fdf3b603c977500df", "m

```

# ds_scout_sonic_63b7_flow（bot-tx-forensics、2026-12-15）

## 仮説
Sonic の唯一の copyable 稼ぎ手 0x63b7028a28b04f5aedd1406718880177e695b220（u_earner_follow: 価格付き 21 件・+4.83 USD・プラス 71.4%・中央値 +0.51 USD・ガス平均 0.0002 USD）と、0x0c56d61464c626d57f5360c865c7bd1edcd09aa3（24h 6 件・推定 +1.17 USD、呼び出し先 0xe4ba0871…・selector 0xc67fe489）の利益の流れは、同じ 2 トークン（wS 0x039e2fb6… と USDC 0x29219dd4…）の swap で、歪みの原因は「同じブロックの直前の取引」か「別会場との価格差」のどちらかである。前者なら速さ勝負（公開 RPC では不利）、後者ならゆっくりでも再現できる。

## 測定方法（bot-tx-forensics の手順）
1. 起点：上記 2 アドレス（notes/earners/sonic-0x63b7028a.md・sonic-0x0c56d614.md）。
2. ERC20 Transfer ログ（topic0 0xddf252ad…）で earner を from/to に持つ取引を、最新から 16,000 ブロック（chunk 4,000、最大 4。Sonic は約 1 秒/ブロック≒4.4 時間）から抜く。
3. receipt の Transfer ログから earner のトークン増減を出し、DefiLlama の実価格（coins.llama.fi、sonic:<token>）で USD 化。
4. 同じ取引の tx.value（ネイティブ S の送金。eth_getTransactionByHash）と gasUsed×effectiveGasPrice（S 価格は wS で代用）を引く。
5. 直近 2 ブロックだけ全 tx（eth_getBlockByNumber full）を取り、earner の tx より前に同じ呼び出し先（tx.to）へ送られた tx の数を数える（before_same_to）。
6. 24 時間に外挿（observed_sec は窓の先頭と最新ブロックの timestamp の差、scale は上限 288 倍）。

## 注意（過大評価を避ける）
- 価格の付かないトークンが 1 つでも動いていたら、その取引は数えない（skipped_unpriced。P31・P14 と同じ）。
- ERC721 の Transfer（value が indexed で data が空＝66 文字未満）は数えない。
- ネイティブ S の受け取り（返金）はログに出ないので、その分は純益を低めに出す。
- wS の wrap/unwrap（Deposit/Withdrawal）は Transfer に出ない。tx.value で入力を拾うが、返金や途中の wrap は拾えないので値は目安。
- 他人からの送金（from != earner）は本人の取引ではないので数えない（skipped_other_sender）。

## 結論の見込み
- speed_race=no かつ observed_sum_usd>0 なら、0x63b7028a の手口をこちらのアドレスで eth_call 再現する単位（1A 候補）を作る価値がある。
- speed_race=yes なら速さ勝負なので、公開 RPC の遅い経路では取れないと判断し、copy 単位は作らない（P35 と同じ罠を避ける）。

## 前後で比べる指標
- 変更前：notes/earners の scout 推定だけ（0x63b7028a 24h 2 件・1.4419 USD、速さ勝負 unknown）。
- 変更後：opportunities（評価取引数）、earners[].est_profit_usd_24h、before_same_to_share、skipped_unpriced、errors。
