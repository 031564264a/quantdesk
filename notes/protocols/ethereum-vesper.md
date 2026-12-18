# ethereum-vesper：Vesper V1／V2（rank 67・TVL 約 5,400 万ドル）

（2026-12-18 15:00 JST、Opus 定期の偵察。入力 wiki status/llama_survey/ethereum.json の earner_candidates＝サーバーが中継 RPC で直近 2,000 ブロックのログと受領書から出したもの。この回は受領書の中身を読めていない＝純益は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：V1 アダプタ 2 件（ログ 11・受領書 4）、V2 アダプタ 2 件（ログ 58・受領書 19）。
- V1 0x6c2693f5…：関数 0x095ea7b3（approve）＝利用者。
- V2 6 者：0x54b2ece5・0x337d8e8e（宛先 0x7a80de9e、関数 0x0000c006）、0x112e1223（0xb6ded2bf、0x000196b3）、0xd5dda1b1（0x782b096a、0xcf482533）、0xc0ffeebabe5d496b2dde509f9fa189c25cf29671（0xe08d97e1、0x1d23a9c4）は WETH・USDC を受け取る。0 の多い関数番号＝ガスを詰めた MEV の契約の形。0xc0ffeeba は u_earner_verify で plausible_evented（清算・裁定の実績）。0xbe866376 は Vesper のプール株を受け取る利用者。
- 読み：Vesper のプールの売買（入出金で動く価格）を Ethereum の速さ勝負の裁定 bot が拾っている。Vesper の係（harvest 等）を誰でも呼べる形は見つからない。
- 判定：**取り手あり／まねない（Ethereum の builder 競争。14:30 の Frax と同じく利益の大半を builder に払う型＝未確認だが同型。Ethereum は本番不可）**
