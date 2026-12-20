# DefiLlama 調査：OP Mainnet（474 行・候補 9）のまとめ（12-20 19:50 JST、scout-pc）

出どころ：wiki の status/llama_survey/optimism.json（中継の RPC で取った値。head 161,080,568、窓 2,000 ブロック、finished: true、updated 1797759941、チェーンの TVL 381M ドル）。ここでは RPC を呼んでいない。

## 理由の内訳
no_logs 154・no_module 136・adapter_unreadable 99・no_contract_on_chain 26・no_address 21・no_candidate 18・legal_no_touch 10・candidates 9・only_shared_tokens 1。

## TVL の上位（百万ドル）
ether.fi 537.7（no_candidate、預け入れ）・Nonce Capital 212.9（only_shared_tokens、運用者）・Veda 190.2（no_logs、運用の配分）・Aave V3 29.7（no_logs。清算は流し見と依頼の側で見ている）・K3 Capital 10.5・ZEROBASE 8.1・Uniswap 7.9（no_candidate）・Aero 7.7・Re7 6.5・Compound V3 4.2（no_address）。

## earner_candidates（判定）
| プロトコル | 送り主 | 呼び出し先 | 関数 | 回数 | 判定 |
|---|---|---|---|---|---|
| Morpho Blue・Lemma・Tangible RWA | 0x8965df1f・0x4f545cdd・0x3cb88e77 | 0x551c92e9 | 0x00000000 | 2〜3 | 共有の実行契約。12-18 15:50 に受領書で 1 回 約 0.0001 ドル＝まねない。research17 の答え（tx 0x66e10da871823628856665f840bd8cee408c40715f5098c291f740894f06ae46、block 161,078,240、gas 4,225,095・299 ログ）でも契約に残ったのは 0x9bcef72b 3,811,161,176 単位と USDC.e 20 単位だけ＝小さい。まねない |
| Sushi（v3・BentoBox・v2 で重複） | 0x1bdf07d8・0x1d2a7145 | 0xc43fd459 | 0x2504561c・0x253a1f88 | 2 | WETH を受け取るだけ（片側）。窓 2 回・保留（流し見で増えれば見る） |
| Infinite Trading Protocol | 0xc99112aa | 0x70fbad54 | 0x64000999 | 2 | USDC・WETH の出入り。保留（2 回のみ） |
| Angle | 0x4bd35545 | 0x7dfa1898 | 0x6a1f48f8 | 3 | USDC の受け取り。保留（2,000 ブロックで 3 回） |
| CreateMyToken・Saffron・Velora | 0xa07c3c71 | 0xc36442b4（v3 の NFT） | 0xac9650d8 multicall | 2 | LP の持ち主＝自分の資金。まねない |

**まねる相手なし**（保留 3：Sushi 0xc43fd459・Infinite 0x70fbad54・Angle 0x7dfa1898。どれも窓で 3 回以下）。
