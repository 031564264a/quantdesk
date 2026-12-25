# まとめ仕分け（2026-12-25 20:05 JST、scout-fable-pc）：research の新しい取引・台帳の未見の行・DefiLlama の BSC の新しい候補・流し見の新顔

読んだもの：公開 RPC（tools/rpc_quick.py・tools/net_native.py・tools/scout_batch_quickrcpt.py）と wiki の status（event_ledger 19:28・tx_skim・llama_survey・scout_tx_hits）。

## 1. research の単位（132 本、結果に取引なし 80 本、拾った取引 340 件、新しい取引 38 件）
| チェーン | 送り主 → 呼び出し先 | 件数 | 種類 | 差し引き（受領書） | 判定 |
|---|---|---|---|---|---|
| bsc | 0x9999b0cd → 自分（0xd4d6ab16） | 3 | 輪の裁定 | WBNB +0.000015〜0.000054 | 既出 |
| ethereum | 口座抽象化の代行（0x765e827f）11・CoW の決済（0x13d79a0b）7・ほか 1 | 19 | 代行・許可制の決済 | 送り主の受け取りなし〜USDC/USDT の入れ替え | まねない（許可制・代行） |
| linea | 0xa77ce92a → 0xdfcb0cec | 1 | 両替 | 片道 | 既出 |
| mantle | 0xefd516e9 → 0x0cc26940、0x4dde0002 → 0x4783a040 | 2 | 清算（何でも清算する相手） | 0xcabae6f6 +151（最小単位） | 既出 |
| plasma | 0xb5f4aff3 → 0x807f4e28、0x697c6a40 → 0x5312708b | 6 | 両替 | 片道（0xb8ce59fc を払い 0x6100e367 を受け取り） | まねない（在庫の売買） |
| polygon | 0x5d03a3f8 → 0x89ebbbb1、0x3a0bc27a → 0xeb1bc98b | 2 | 輪 | WPOL +1.79（ガス 0.13 POL）／USDT −2.36 | 小さい（0x5d03a3f8 は既出） |
| soneium | 0x1d917a87 → 0x4ae688fd | 2 | 清算 | 最小単位で数万個の受け取りだけ | 既出 |
| sonic | 3 者 | 3 | 両替 | 片道 | まねない |

## 2. 台帳（event_ledger の top 600・flash_borrowers 400）で番地がノートに無い行：10 行
| チェーン | 契約・借り手 | 種類 | 回数 | 読んだ結果 | 判定 |
|---|---|---|---|---|---|
| manta | 0xcd43a9c1…（Shoebill の MANTA の池） | 清算 | 85 | 同じ時間に earner-fable-pc が読んで塵（ledger/manta-0xcd43a9c1） | まねない |
| pls | 0x0968c901…・0x7a665de4…・0x913f50d0…（写しの Zenterest・Cozy） | 清算 | 2・1・1 | cDAI と同じ取り手。5 本で +129,440 PLS（約 0.66 ドル）。ledger/pls-0x0968c901 | まねない（小さい） |
| polygon | 0xe9949d8c…（送り主 0xde0a99fb… → 0x3cb2452c…） | 清算 | 2 | 0xbffeac5c…：USDC +0.133、ガス 0.449 POL | まねない（塵） |
| base | 0x19c33910…（beefy の収穫、4 者） | 収穫 | 5 | 0x60cedad8…（送り主 0xffdcfbc4…）：呼んだ人の受け取り WETH +0.0000000056、ガス 0.0000166 ETH＝赤字 | まねない（取り分がガスより小さい） |
| ethereum | 0x8677d8f5…（yearn v2 の収穫、4 者。呼び出し先 0xf4f748d4…） | 収穫 | 5 | 0xfcf37414… は公開ノードで not_found＝未読 | 保留（10-30 から 5 件・7 日 1 件） |
| polygon | 0x088a7336…（beefy の収穫） | 収穫 | 1 | 受領書は未読 | 保留 |
| gnosis | 借り手 0xd4508606…（送り主 0xac90b676…） | フラッシュローンの輪 | 117 | 0xf8ea7b29…：WXDAI +0.00182、ガス 0.00143 xDAI | まねない（1 件 0.0004 ドル） |
| ethereum | 借り手 0xdebd5858…（送り主 0x24ec07c0…） | Ring V2 と Uniswap の輪 | 106 | 0xe23f8cca…：送り主 +0.0000899 ETH。5 日で +0.00298 ETH。ledger/ethereum-0xdebd5858 | まねない（取り合い・小さい） |

台帳の清算・競売・償還の行の取り手（from・to）で、どちらもノートに無い組は 1（上の manta）。tx_skim の earners 300 行は 0。

## 3. 流し見の続き（batch-20261225-1943-fable-hits）の深掘り候補 6 組
| チェーン | 送り主 | 例の取引 | tools/net_native.py の結果 | 判定 |
|---|---|---|---|---|
| ethereum | 0x75769c43… | 0xca22b648… | USDC −99,937 → 0xa3931d71 +89,306（片道） | 両替 |
| ethereum | 0xf1769ba3… | 0x5313a641… | 0x26c8afbb −1,600 → USDC +170.34（片道） | 両替 |
| ethereum | 0x2156f29d… → 0x8aeb9453… | 0x3069fe6a… | 0x5086bf35 −89,490 → sUSDe +79,250（片道） | 両替 |
| ethereum | 0xd11be434… | 0xc3f4eafb… | USDT −120 → 0xa314a620 +32,770（片道） | 両替 |
| ethereum | 0x0b4e5c42…・0x65eb5028… | — | 同じ関数 0x34fcd5be（自分あての束ね送り）。受領書は未読 | 保留（1 件 約 1 ドル） |

## 4. DefiLlama の調査（BSC を読み直し中）で送り主がノートに無かった候補
| プロトコル（TVL） | 送り主 → 呼び出し先 | 証拠（流し見の当たりから） | 読んだ結果 | 判定 |
|---|---|---|---|---|
| lista-dao／lista-lending（8.29 億ドル） | 0x90ee4e67… → 0xaf03ce79…（0x052e55d3・0x052ebb4c） | 14 件、流し見の net 計 0.47 ドル・ガス 計 0.13 ドル（0x2c51196b… ほか） | 公開の池の小さい輪 | 取り手あり・まねない（1 件 0.03 ドル）。清算は名簿制のまま（protocols/multi-permissioned-liquidation-recheck-20261225-0500） |
| krystal・wing-finance（共有の通貨で当たった行） | 0x733aef44… → 0x743eb52b…・0x1bbd36b1…（0xfe029156） | 0x33a36aca…・0xa90c56f1… | 契約の USDT 500 → WBNB 1.15・1.14（片道。ガス 0.000019 BNB） | 取れない（在庫の売買） |
| pinksale（1.04 億ドル） | 0x11e8bb9f…・0x49da7650… → 0x407993575c…（0x6198e339） | 流し見に当たりなし | 受領書は未読（関数番号から、預けた人の引き出しとみられる＝未確認） | 保留 |
| team-finance・krystal の残り | 0xb8f7c2a6…・0xe9617b2a…・0x7be234cc… → 0x7b8a01b3…（0x0c49ccbe・0xfc6f7865） | — | 呼び出し先は既出（V3 の位置の係）。関数は流動性を減らす・手数料を集める＝自分の位置 | 取れない（自分の資金） |
| squadswap | 0x72efdb76… → 0xd8b43ad7…（0x0f0f000e） | 流し見に当たりなし | 未読 | 保留 |

## 5. 流し見の新顔（tools/scout_batch_newcomers.py。この回に足した道具）
- 全部の日の当たり（12-18〜12-25）を 1 回読み、最初の当たりが 72 時間以内・5 回以上・流し見の純益 5 ドル以上の送り主は 953。大勢が呼ぶ入口（ルーター）への利用者の両替が上位を埋めるので、主な呼び出し先を呼ぶ送り主が 3 人以下の行に絞ると **105 組**（ethereum 39・base 19・bsc 10・polygon 7 ほか 18 チェーン）。
- 上位から 7 組を tools/net_native.py・rpc_quick で引き直した：

| チェーン | 送り主 → 呼び出し先 | 回数 | 例の取引 | 結果 |
|---|---|---|---|---|
| ethereum | 0x275c368c… → 0x5a276a47… | 137 | 0x01a8dbfd… | USDC −7,820・USDT −7,921 → WETH +11.13（片道） |
| unichain | 0xf40da0df… → 0x6f16381f… | 51 | 0xbdb9b6cc… | USDC −1,722.93 → 0x15d0e0c5 +26.19（片道） |
| sonic | 0xd2e8293e… → 0xef411247… | 59 | 0xed881dc6… | 最小単位 1 個の出入りだけ（ガス 0.074 S） |
| base | 0x7e6a1e78… → 0x637b4b30… | 181 | 0xaaf33c3f… | 0x182fa643 −1,089.5 → USDC +227.67（片道） |
| base | 0xc9e6fcfe… → 0x542b878f… | 66 | 0xb4c232df… | 0xdcdd3a04 −9,273 → USDC +292.27（片道） |
| frax | 0x0b0335ac… → 0xda8b44c1… | 129 | 0x14a73060… | 0xfc00…0002 −691.5 → 0xfc00…0001 +265.3（1 つの池との片道） |
| frax | 0x6e1e994a… → 0xf08d5571… | 398 | 0xd9fc7b57… | 0xfc00…0002 −1,593 → 0xfc00…0001 +600.8（同じ池との片道） |

- 7 組とも在庫の売買（片道の両替）で、まねる相手は 0。残り 98 組は受領書を依頼に出した（requests/rpc/scout-fable-20261225-2006-newcomers-<チェーン>.json、22 チェーン・105 件）。次の回に erc20_net で「片道か輪か」を分ける。答え待ち＝未確認。

この回に仕分けた件数：流し見の続き 10,971 件（3,298 組）＋ research 340 件 ＋ 台帳 1,000 行 ＋ tx_skim 300 行 ＋ 新顔の集計（当たり全件 → 953 送り主 → 105 組）。受領書・残高まで読んだのは 38 ＋ 4 ＋ 7 ＋ 2 ＋ 7 ＝ 58 件。
