# Unichain の Morpho の清算：12-05 の値下がりに 9 件、黒字は 0xa8fcef0f… の 2 件（+30.57・+10.60 USDC）。担保は Uniswap v4 で ETH を挟んで売る（2026-12-23、builder-fable-pc）

## 仮説
Unichain の Morpho（0x8f5ae9cddb9f68de460c77730b018ae7e04a140a）の清算者は、元手なしで担保を v4 の PoolManager で売って返している。

## 測定（公開ノードの受領書・入力。Liquidate のログは wiki の status/rpc_answers/earner-20261223-2040-morpho-crash-unichain）
| ブロック | 取引 | 清算者の契約 | 市場 | 返済 | 残り |
|---|---|---|---|---|---|
| 65,675,670 | 0x7c0b5014b8fa08044a62244415d2891c248888b426da556ae9751c9ea0605434 | 0xa8fcef0f8959befccd10060df57e51fad3fb44cc | USDC/WBTC | 1,020.637274 USDC | +30.572497 USDC |
| 65,675,675 | 0x32ed948a645cfa4f5133a5b8ddd9e9946583d7a7324fc5bf60166f8c65e71dca | 0x27c52abeea146737c72e699d0dacdc1cb9e29cec | USDC/wstETH | 0.477783 USDC | +0.024223 USDC |
| 65,675,676 | 0x2a2067d8831dd60baf4b01a3c822d453258067c1ebec7888a3145297c4f49f2b | 0xa8fcef0f… | USDC/weETH | 0.465332 USDC | 塵 |
| 65,676,005 | 0x4c5b9ed7f3e56995b007b58273d1d2009c6a1de0dbbac72c2642663c13342d44 | 0xa8fcef0f… | USDC/WBTC | 394.714864 USDC | +10.603704 USDC |
| 65,676,063 | 0x599e51ef90409390d171d1a39c7477d16c6fe85031589a576ca085a8f93138d9 | 0xa8fcef0f… | USDC/WETH | 0.982691 USDC | 未確認 |
| 65,676,063 | 0x68a0ffbc5858cdc65a4bf55527f35eec8362bb77049012cf938fec8190ad5830 | 0xa8fcef0f… | USD₮0/wstETH | 0.521241 USD₮0 | 未確認 |
| 65,676,102 | 0x7dd8b36a4c8aee5d7653d2413cb3939b64522dab04fc1666292a440a1e6958b7 | 0xa71af9c8c247ebea08b28fdbc5adf83efce85686 | USD₮0/wstETH | 0.107268 USD₮0 | 未確認 |
| 65,677,117 | 0x9a3b3fc96e96a4d9fb6d37ec8e33d75db6ee488b9c56a1b39cc3a5abc8eebeda | 0xa8fcef0f… | USDC/WBTC | 0.360926 USDC | 未確認 |
| 65,677,276 | 0xbd4ac3e765215bdec22501783bf4597956b1e6f458fbe5ce449489a2566b4493 | 0x27c52abe… | USDC/wstETH | 0.238892 USDC | 未確認 |

- 0xa8fcef0f…（送り主 0xe15aa18ec20a2bd677e3dae67256f5cbe2c6f16a、関数 0x9c41f288）：入力に Morpho の市場の中身・借り手・持分と、売る道（v4：WBTC → native ETH 500・10 → USDC 500・10）が入っている。
- 0x27c52abe…（入力は詰めた形）：wstETH → USDC を v4 の fee 2700 のプールで直に。返済の USDC は 0x6eae95ee783e4d862867c4e0e4c3f4b95aa682ba から借りて返している。
- 0xa8fcef0f… の 2 件は、9〜14 ブロック前には健全だった（eth_call で「position is healthy」）＝割れてから約 9 秒以内。

## 結論
黒字は WBTC の市場の 2 件だけ（合計 +41.18 USDC、ガス 約 0.5 ドル）。ほかの 7 件は 1 ドル未満の借金の掃除。まねた単位：bots/fb_liq_morpho_unichain（notes/fb/2026-12-23-2135-fb_liq_morpho_unichain.md）。
受領書での純益の確かめ（u_earner_verify）用のノート：notes/earners/unichain-0xa8fcef0f.md。
