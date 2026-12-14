# ds_scout_thin_backrun_sonic（DeepSeek 作り手、2026-12-15 05:52 JST、new_scout）

## なぜ
Sonic は実測ガス代 0.0002 ドル（notes/earners/sonic-0x63b7028a.md）で、copyable の稼ぎ手 0x63b7028a が S/USDC.e のスワップを 21 件中 15 件プラス（+4.83 ドル）で回しており、薄いプールの歪みを取る主体が Sonic にいるかをまだ確かめていない。thin-pool-backrun の scout は bsc・gnosis・l2・newchains・polygon・unichain に既にあるので、同じ型を Sonic の薄いプール（reserve 2,000〜400,000 ドル）に広げ、大口 Swap ログの直後の逆方向 Swap とその receipt を調べる。

## まねる相手（根拠）
scout なので調べるイベントを書く：Sonic の薄いプール（GeckoTerminal の 24h 出来高上位 16・reserve 2,000〜400,000 ドル）の Swap(V2 topic 0xd78ad95f… / V3 topic 0xc42079f9…) ログで、reserve の 5% 以上の大口スワップの直後 6 ブロック以内に同じプールで逆方向スワップが入るかを読み、その tx の receipt の ERC20 Transfer 純増 − 実測ガスを出す。既存の根拠ノート：notes/earners/sonic-0x63b7028a.md（0x63b7028a28b04f5aedd1406718880177e695b220、swap selector 0xa026383e、呼び出し先 0x5543c6176feb9b4b179078205d7c29eea2e2d695、copyable 71.4%）と notes/earners/sonic-0x0c56d614.md（selector 0xc67fe489、pool 0xb1bc4b830fcba2184b92e15b9133c41160518038）。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": [], "big_swaps": 0, "backruns": 0, "swaps": 0, "pools": 16, "blocks_scanned": 401, "chunks_ok": 1, "rpc_calls": 3}

```

# ds_scout_thin_backrun_sonic（新規 scout、2026-12-15）

## 仮説
- Sonic はガス代が実測 0.0002 ドルと安く（notes/earners/sonic-0x63b7028a.md）、copyable の稼ぎ手 0x63b7028a が S/USDC.e のスワップで 21 件中 15 件プラス（+4.83 ドル、中央値 +0.506 ドル、平均ガス 0.0002 ドル）を回している。
- thin-pool-backrun の型（notes/sources/nomipoyo.md）は、薄いプールに大口の売買が入って価格が歪んだ直後に同じプールで逆方向に取るもの。bsc・gnosis・l2・newchains・polygon・unichain では scout が既にあるが、Sonic は未確認。Sonic の薄いプール（reserve 2,000〜400,000 ドル）で大口スワップの直後に逆方向スワップを入れて稼いでいるアドレスがいるかを探す。
- 0→1 ではない：型の出典はノミぽよの記事、対象チェーンは既存の稼ぎ手（0x63b7028a・0x0c56d614）がいる Sonic。

## 測定方法
- GeckoTerminal（api.geckoterminal.com / networks/sonic/pools, trending_pools）で Sonic のプールを拾い、reserve_in_usd が 2,000〜400,000 ドルの薄いプールを 24h 出来高上位 16 に絞る（取れない時は DexScreener の S ペアで代替）。
- 10 分ごとに前回の続きから最大 1,200 ブロック（400 ブロックずつ）の Swap（V2 topic 0xd78ad95f… / V3 topic 0xc42079f9…）ログを中継 research/sonic 経由で読む（X-QD-Caller で名乗る）。
- スワップの USD 額（プールの token 価格 × 数量）がプール reserve の 5% 以上を「大口」とする。
- 大口の直後 6 ブロック以内・同じプール・逆方向・同じ tx でないスワップ（大口の 20% 以上の出来高）を「バックラン」とみなし、その tx の receipt の ERC20 Transfer 純増（tx.from、無ければ Swap の recipient）− 実測ガス（gasUsed × effectiveGasPrice × S 価格）を推定純益にする。価格の分からないトークンが動いていたら見積もりを出さない（P31 と同じ保守側）。
- 24 時間窓でアドレスごとに回数・利益・平均ガス・race（同じ/次のブロックなら yes）を集計し、earners を上位 10 件返す（notes/earners/ に自動で書かれ、次の作り手の根拠になる）。

## 結論の見込み
- 見つかれば sonic-<addr>.md が notes/earners に増え、atomic なバックランなので 1A（同じ取引の eth_call で再現できるか）の候補になりうる。
- 見つからない場合も「Sonic の薄いプールではバックランが取られていない」という取れなかった記録になり、同じ探索を繰り返さない。

## 前後で比べる指標
- 前：新規（0）。
- 後（24 時間）：big_swaps、backruns / big_swaps、earners の人数と est_profit_usd_24h の合計、speed_race=yes の割合、rpc_calls/step と errors。
- 良：earners 1 件以上・speed_race=yes が 5 割以上・backruns/big_swaps ≥ 0.1。悪：big_swaps ≥ 20 で backruns 0、または blocks_scanned 0 のまま。

