# ethereum-resupply：Resupply（rank 92・TVL 約 3,200 万ドル）

（2026-12-18 15:00 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で直近 2,000 ブロックのログと受領書から出したもの。この回は受領書の中身を読めていない＝純益は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：アダプタ 3 件（0x41990500・0x22222222e9・0x10101010e0）。ログ 43（0xce405e67 が 2）・受領書 14。
- 候補 0x0cd7e166…：宛先 0xca11bde0（Multicall3）、関数 0x252dba42（aggregate）、CRV・WETH・stETH を受け取る。
- 読み：Multicall3 でまとめて報酬を受け取る利用者（自分の報酬）。Resupply の清算・償還の取り手は候補に出ていない（0xce405e67 の中身は未確認）。
- 判定：**取れない（利用者の報酬受け取り）。Resupply の清算・償還は未確認＝次に 0xce405e67 の署名を確かめる**
