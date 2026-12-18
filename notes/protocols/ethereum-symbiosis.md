# ethereum-symbiosis：Symbiosis（rank 247・TVL 約 159 万ドル・Cross Chain Bridge）

（2026-12-18 16:40 JST、Opus 定期の偵察（PC）。入力 wiki status/llama_survey/ethereum.json（head 26655303・2,000 ブロック）の earner_candidates＝サーバーが中継 RPC で取ったもの。受領書の中身は未確認。Ethereum は limits.yaml の max_gas_gwei 0 で本番不可）

- 読んだもの：ログ 0x31325fe0 339・0x5a297b2c 339・0xaeef64b7 25・Transfer 125。生きているアドレス 40 件中の一部。
- 候補 0x67f9b3e5…：宛先 0x55239859 関数 0x84d61c97 を 5 回、WETH +0.00075・USDC の受け取り、ガス 0.000229 ETH（読んだ数字）。0x4189b411…：宛先 0xe73a4e20 関数 0x5ec99fa9 を 2 回、WETH +0.000266・ガス 0.000094。0x777cc339…：宛先 0x9fc77f42 を 2 回、WETH +0.000237（Kipseli にも出る同じ送り主）。
- 読み：ブリッジの中継者（relayer）・ソルバーが、相手チェーンの依頼を満たして手数料を受け取る形の疑い。受け取り − ガスはほぼ 0（0x67f9b3e5 は WETH 0.00075 − ガス 0.00023）。中継者は許可制か未確認。
- 判定：**未確認（RPC の依頼 scout-20261218-1640-llama-eth-new の答え待ち）**。Ethereum のガスで本番不可。
