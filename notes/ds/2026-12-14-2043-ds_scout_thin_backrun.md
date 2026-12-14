# ds_scout_thin_backrun（DeepSeek 作り手、2026-12-14 20:43 JST、new_scout）

## なぜ
判定役の指示（試験中の thin-pool-backrun 型で稼ぎ手を探す scout を優先、清算の新規は禁止）に従い、薄いプールで価格が数%動いた直後に逆方向スワップで戻している主体を research レーンの Swap/Sync ログから探す。既存 scout は清算・keeper・通常スワップの全体像で、歪みの直後 0〜3 ブロックの逆方向スワップ（バックラン）を数える単位が無い。

## まねる相手（根拠）
notes/sources/nomipoyo.md（thin-pool-backrun 型の手順 2・3・4）、notes/judge/latest.md（20:20 の作り手への指示 2）、イベント Swap(address,uint256,uint256,uint256,uint256,address)=0xd78ad95f… と Sync(uint112,uint112)=0x1c411e9a…

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 1, "earners": [], "earners_count": 0, "chains_ok": 4, "swaps_scanned": 0, "window_blocks": 2000, "sec": 11.17}

```

# ds_scout_thin_backrun（薄いプールの大口スワップ直後のバックラン）

## 仮説（型：thin-pool-backrun、notes/sources/nomipoyo.md）
- 薄いプールに大口の売買が入ると、そのプールの価格だけが数%以上歪む。
- 直後（同ブロック〜数ブロック）に逆方向のスワップで戻す主体がいるなら、そのアドレスは「歪みの取り分 − 往復手数料 − ガス」を繰り返し稼いでいる。
- あいかわ原則の「小口の一過性のエッジ」に合う型で、清算・裁定の大口と違って原資で勝負しなくても窓があるかを数字で見る。

## 測定方法（step がやること）
1. GeckoTerminal の /networks/{sonic|celo|mantle|avax}/pools から、vol24 / reserve が大きい（＝少額で価格が動きやすい）プールを6本/チェーン選ぶ。
2. 中継 research レーンの eth_getLogs で、そのプールの Swap と Sync を直近 2000 ブロック（範囲が取れない提供元は 500/200 に自動で縮小）読む。
3. Sync（スワップ直後の準備金）から逆算したスワップ前の準備金で、価格変動率（2% 以上）とサイズ（準備金の 1% 以上）を判定する。
4. その直後 0〜3 ブロック以内の逆方向スワップ（別取引・別送信者）をバックランとみなし、送信者アドレス・呼び出し先・selector を記録する。
5. 利益＝「歪む前の価格で戻した場合の取り分（token1 建て）× GeckoTerminal の token1 実価格 − 実測ガス（receipt の gasUsed×effectiveGasPrice×ネイティブ実価格、価格は coins.llama.fi）」。
6. earners は上位10件・純益プラスのみ。speed_race は同一/次ブロックなら yes。

## 結論の見込み
- 型が生きていれば、sonic/celo/mantle/avax の V2 フォークで、同じ EOA が数ブロック以内に逆方向スワップを繰り返す形で出る。
- 出ないときの見込み：スワップ自体が少なく価格が 2% 動かない／バックランが同一 tx 内のルーター経由（別プール）で完結している、のどちらか。その場合は swaps_scanned と window_blocks を見て、チェーンを替えるか同ブロック内の複数 Swap ログを拾う形に広げる。
- 速さ勝負の側面は speed_race のみ記録（scout なので won/lost はまだ出さない）。

## 前後で比べる指標
- 前：notes/earners のバックラン主体は 0 件（清算・keeper・通常スワップの記録のみ）。
- 後：earners の件数、count_24h >= 2 のアドレス数、opportunities、positive、est_net_usd、errors、swaps_scanned、chains_ok。
- 判定：2回続けて earners 0 ならチェーン・窓・条件を見直す（DISABLED ではなく条件変更）。earners が出たら同じアドレスの取引を 20 件以上集めてプラス率を出す工程（判定役の指示 3）へ渡す。

