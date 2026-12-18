# ethereum-sushiswap：SushiSwap（rank 97・TVL 約 3,000 万ドル）

（2026-12-18 15:00 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で直近 2,000 ブロックのログと受領書から出したもの。この回は受領書の中身を読めていない＝純益は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：アダプタ 7 件（工場 0xc0aee478・0xc35dadb6 ほか）。ログは Transfer 17 だけ＝プール本体が入っていない（no_logs に近い）。
- 候補 0x6f885904…：宛先 0x29c81e5a、関数 0x04190701、WETH を受け取る（3 取引）。宛先は公開ルーターではない＝個人の売買・裁定の契約の形（未確認）。
- 判定：**保留（受領書未確認。Ethereum なので作れても本番不可。プールは工場の PairCreated からたどる必要＝提案）**
