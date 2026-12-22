# 報酬のイベントの名前から逆に探す：5 契約が見つかり、どれも残りはほぼ 0（2026-12-23 05:32 JST、earner-pc）

## 仮説
呼んだ人に報酬を払う契約は、KeeperPaid・Incentivization のような名前のイベントを出す。名前の印だけで全チェーンのログを探せば、台帳にも流し見にも無い仕組みが見つかる。

## 測定（公開 RPC。40 個の名前を 1 本の eth_getLogs にまとめる。tools/scout_batch_reward_names.py）
読めた区間：ethereum 14／14（1,000 ブロックずつ）、gnosis 9／9、optimism 19／22、arbitrum 10／22、base 8／22、polygon 6／22、avalanche 6／20、**bsc 0／20**。

| チェーン | 契約 | 何をしているか | 測った数字 | 判定 |
|---|---|---|---|---|
| arbitrum | 0xd1a0060ba708bc4bcd3da6c37efa8dedf015fb70（Beanstalk、関数 gm 0x64ee4b80） | 1 時間に 1 回の締め。報酬は 1 秒に 1% ずつ増える | 4 時間続けて 0x355909c30e68b79479f79b8c3ba848ce66989a02 が毎時 116〜117 秒後に取る＝**誰でも取れる時間が約 2 分ある**。報酬 3.17 BEAN は売り場の中身の比で 約 0.155 ドル、ガス 0.0000964 ETH＝0.143 ドル。残り 約 0.01 ドル | まねない（待つのは損得が合うまで待っているため。BEAN の値段かガスが 2 倍以上動いたら見直す） |
| ethereum | 0x4316f36f6081c10da1cb4ecb7bee82997d326084（NFT の買い付けの代行。何の計画かは未確認） | 買い付けを進めた人にガス代＋少しを native で払う | 約 2 日で 69 取引・80 回・8 者以上。受領書 28 件の合計は受け取り 0.00639 ETH、ガス 0.00529 ETH＝残り 0.0011 ETH（1 件 約 0.06 ドル）。同じブロックに何者も並ぶ | まねない |
| ethereum | 0x805befce3546948f64418d939fbf8bf57a9152da | 呼ぶと 40 トークン（0xff6bdb2cc116791c5c0163979b8bdf225ddd95e4）が出る | 0x7a80de9ef010f3a22bcd69e293296b1cd526ce8c が 8 回とも取る。売ると 0.0243 USDC、ガス 0.0000158 ETH＝0.023 ドル | まねない |
| ethereum | 0x5824850d8a6e46a473445a5af214c7ebd46c5ecb（Olympus の Heart） | 前に閉じたもの | 6 回 | 閉じたまま |
| base | 0xd1a0d188e861ed9d15773a2f3574a2e94134ba8f（Pinto） | 前に閉じたもの | 1 回 | 閉じたまま |

- 証拠の取引：arbitrum 0xa3c28cf47e6ce014ecdd39b37ae9f5340d043f265aacad99e5460f5ad4824aeb・0xf964dac2b945af861b3f462cb729637c4c307fc4e9076ce829be463d05febc2e、ethereum 0x2b77245d598aef60de90bbea03e350556c7dd9341a83b9a818bfd7b136fd84fe・0x19a3267f561da67912ff0ce870f3e01b53ae77789c76ce621bb2bca8f3bc074c

## 結論
- 探し方は効く（知っている 2 件も拾えたので、印の計算は正しい）。見つかったものは作らない。
- 名前は推測なので、0 件でも「無い」とは言えない。bsc は 1 区間も読めていない。
- 残り：19 チェーン・15 万ブロックずつを依頼した。次の回に `python tools/scout_batch_reward_names.py read <答え>` で読む。
