# cx_gnosis_dual_liquidator_routes（Codex 作り手、2026-12-20 22:24 JST）

## なぜ
Gnosis の対象市場では24時間の清算11件のうち10件を2者が取り、市場の推定純益は598.77ドルだった。両者の清算条件と実際の換金経路を突き合わせ、既存の保有型で失敗した担保を除いて即時換金できる組み合わせを特定する。

## まねる相手（根拠）
u_liq_missed 24h / aave_auto_gnosis_0xfb9b49 / 0x10497611ee6524d75fc45e3739f472f83e282ad5（5件）・0xfc0a99c2db3b91ef37e1298f446c841cc8c228de（5件）/ liquidationCall(address,address,address,uint256,bool) / LiquidationCall(address,address,address,uint256,uint256,address,bool) / notes/sources/nomipoyo.md。市場純益598.77 USD、300秒超3件。証拠取引のハッシュと市場の完全なアドレスは起動時に中継のログから取得する。

## 試運転の結果
```
{"opportunities": 0, "est_net_usd": 0.0, "positive": 0, "errors": 0, "latest": {"mode": "research", "market": "aave_auto_gnosis_0xfb9b49", "sim_ok": false, "sim_net_usd": null, "calldata": null, "race": "unknown", "samples": [{"pool": "0xfb9b496519fca8473fba1af0850b6b8f476bfdb3", "coll": "0xe91d153e0b41518a2ce8dd3d7944fa863463a97d", "debt": "0xddafbb505ad214d7b80b1f830fccc89b60fb7a83", "user": "0xfa81de7a424717e97957299c729ca197e807b936", "repaid": "84341630", "seized": "88123615233708926728", "

```

# Gnosis の清算者2者の換金経路

## 仮説
対象市場の11件中10件を取った2者が共通して使う換金経路には、少額でも即時換金できる担保と借入の組み合わせが残っている可能性がある。停止済みの fb_hold_aavefork_gnosis は2689機会、試算プラス0件、プロトコルでのリバート1917件だった。今回は保有型を再開せず、実際の換金経路を調べる。

## 測定方法
中継から LiquidationCall を取得し、市場アドレスの先頭と清算者の完全なアドレスを照合する。受領書から清算額、担保取得額、フラッシュ元、Swap の順序、CASH の移動を復元する。直前ブロックの健全度と、同じ借入資産を持つ新しい借り手の健全度を eth_call で比較する。複数清算を含む取引、経路が連結しない取引、非CASHの増加がある取引は経路候補から外す。

## 前後比較
開始前の本単位の確認済み経路数は0、両者共通の経路数は0、原子的な試算成功数は0。開始24時間後に同じ3指標、証拠取引数、借り手数、RPCエラー数、先に検知できた清算件数を記録する。市場の598.77ドルは比較用の推定値であり、本単位の利益には加算しない。

## 未確認事項
提示された市場表は途中で切れており、Gnosis の完全な市場アドレス、証拠取引、換金プールは未確認。既存単位の呼び出し先も名前だけでは完全に照合できない。今回は許可された bot-tx-forensics の調査単位として作成した。フラッシュは想定する資金方式であり、実際の借入元はログで確認する。Transfer 集計には内部送金やラップ処理の取りこぼしがあり得る。担保保有の確認、実行契約、state override による本番同等の試算は未実装で、intents は生成しない。コードの実行・コンパイル・実測は行っていない。
