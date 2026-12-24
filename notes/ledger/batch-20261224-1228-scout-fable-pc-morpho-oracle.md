# Morpho Blue の市場で oracle.price() が取り消すもの（2026-12-24 12:28 JST、tools/scout_batch_morpho_oracle.py、scout-fable-pc）

読んだもの：Morpho の CreateMarket（0xac4b2400…）を公開ノードで全期間 1 回、市場ごとに market(id)・oracle.price()・通貨の名前を Multicall3 で（latest）。
読めたのは flr・katana・plume-mainnet の 3 チェーン・181 市場。arbitrum・arc・berachain・ethereum・base・hyperevm・kaia・monad・optimism・polygon・okb・unichain は公開ノードがログを断った（範囲を割っても 0 件・断り）＝未確認。
借金・預けは「借りる通貨」の桁で割った値。plume の xUSD／USDC の 11 億は桁の読み違いの疑いがあり未確認。

flr：市場 17、借金あり 11、値段が取り消し・0 の市場 0（うち借金あり 0）
katana：市場 116、借金あり 68、値段が取り消し・0 の市場 4（うち借金あり 1）
plume-mainnet：市場 48、借金あり 23、値段が取り消し・0 の市場 18（うち借金あり 8）

| チェーン | 市場 | 担保／借りる通貨 | 値段の係 | 値段 | 借金 | 預け | LLTV |
|---|---|---|---|---|---|---|---|
| katana | 0x76fce06809cf2294d678fe25dbdc192b4372552717d4d12007c552b72de5dff2 | LBTC／dUSD | 0xd00c9841fbe69b1d31bf57446f88529729db8260 | 取り消し （中身なし） | 43,627.74 | 43,627.79 | 0.770 |
| katana | 0x288c8ad1bd27163caa0c9598c81afd87dce50f06b54cf2b4dc91d5e63d5a606b | JitoSOL／vbUSDC | 0x36e03469335b7f2ef51aaeb914b76c038645679a | 取り消し （中身なし） | 0.00 | 0.00 | 0.860 |
| katana | 0x6d133de1f0cc44e5e2badcdba08a3406d084d85633778da13519929e50931b79 | sfrxUSD／AUSD | 0x55734b2bd99448e7aa088ee504b7983ff63dd22f | 取り消し （中身なし） | 0.00 | 0.00 | 0.915 |
| katana | 0xca38ab7e2ce959428ca12a09ce6679bccd30530de9008bf29c1e1c3e26d64938 | YT-avKAT(KAT／KAT | 0x707250da9a1b86d0b8456df9f9870f1066bcc891 | 取り消し 0xa43e8546 | 0.00 | 0.10 | 0.625 |
| plume-mainnet | 0x82e7ab8ccabaac59b5f397507ed031ebf19a9a5b2657c00c93bc2423cd0a890d | xUSD／USDC | 0x6089f561cc50572c1b9412f3d437bf58169391e8 | 取り消し 0xbc97cdd2 | 1,115,851,982.82 | 1,115,851,982.82 | 0.860 |
| plume-mainnet | 0x4e5b50278bf256f0af3d2b696545cba3de02dacba6bea930bdd5cf83dd4304f4 | WPLUME／pUSD | 0x1a9999bd6c06a68ebe3a93e6f10ea1ff2cde0dc8 | 取り消し 0xbc97cdd2 | 45,481.40 | 45,481.40 | 0.770 |
| plume-mainnet | 0x8d009383866dffaac5fe25af684e93f8dd5a98fed1991c298624ecc3a860f39f | sdeUSD／pUSD | 0xbb1b44e3371f4b13fc6d9aabf6be91da079718cb | 取り消し 0xbc97cdd2 | 2,744.25 | 2,744.28 | 0.915 |
| plume-mainnet | 0x9ea0ad4bd724595b9d2b4fe037e9ed063de91b2d63d15e08734f58d6f271a9b3 | yUSD／pUSD | 0xabe6bd4dde10511537a44d0ab09dd1f93927b5d4 | 取り消し 0xbc97cdd2 | 1,425.54 | 1,875.61 | 0.915 |
| plume-mainnet | 0x5e8e0be08062c65b150966b39696dfac1563479af588f9e98a9af54e398f42c8 | nBASIS／USDC.e | 0x3127a57f42f08de747e56e62ad3eb5d1cff4ea87 | 取り消し 0xbc97cdd2 | 310.84 | 310.84 | 0.915 |
| plume-mainnet | 0x4bde7edc4360a5f897f7e7f44228da8094993e51fae47f9e3d42b20b68fa6e49 | yUSD／pUSD | 0x2860f02a86f4392d4dc1d61b8c144d4e4262a84f | 取り消し 0xbc97cdd2 | 6.74 | 48.09 | 0.915 |
| plume-mainnet | 0x9d0c773a6c32844767a68eb354475d6ea19c9a07623120879363a3ebfe1e56c6 | wsrUSD／pUSD | 0x1edba1f56d0a51f618d41ecfbb71fa08d03fcd0b | 取り消し 0xbc97cdd2 | 1.35 | 75.08 | 0.915 |
| plume-mainnet | 0x1cdecbb3f756f9a8d3b388bae9d9d2b9b14091cef8e921a636e8107f50f2eece | wsuperOETHp／WETH | 0x29356cc56a3c47f7f4b7754bcd80e94d43d7a1b0 | 取り消し 0xbc97cdd2 | 0.05 | 0.17 | 0.915 |
| plume-mainnet | 0x930567a509735f4e62958241719eb316450981f74f32acdba044b493e1d10f14 | nALPHA／pUSD | 0x780b1a3e94cc69595f54e887923edac1e3547103 | 取り消し 0xbc97cdd2 | 0.00 | 0.01 | 0.915 |
| plume-mainnet | 0xedbaebc3842f276b4d07e35fc24bea59cd93a3e501e9677f9a4f283f992f4950 | nBASIS／pUSD | 0xea6718cd2faaa0ebddfee9d9cd1ccc04799e1fba | 取り消し 0xbc97cdd2 | 0.00 | 0.01 | 0.915 |
| plume-mainnet | 0xa9b89be85d058d23345e95a046a8bea9e7888ec8b37233962e5f4edddb02e862 | nTBILL／pUSD | 0xa9dae75acf8a17eed0ee9f6d8267a181cf4746e4 | 取り消し 0xbc97cdd2 | 0.00 | 0.01 | 0.915 |
| plume-mainnet | 0xedb714d1eeb68f13f6f346bee67cb1cd309819575dca8d12351d09b8d309b7fa | nELIXIR／pUSD | 0xa600ae474450b311539282eb825596543f716c10 | 取り消し 0xbc97cdd2 | 0.00 | 0.01 | 0.915 |
| plume-mainnet | 0x47ed86adf820d3fd4b3de6f57bd2b275aca9b4c567b93fc842fb5d5374bb2061 | nINSTO／pUSD | 0x958288b5dd37fbf7edcecb5fd5eaa47488941c1b | 取り消し 0xbc97cdd2 | 0.00 | 0.01 | 0.915 |
| plume-mainnet | 0x68e736ed464a8192648a6a247a8c3ab9f895cd1c8249d5540269ecd9d9d631b4 | yUSD／pUSD | 0xdb501dea35aff27ae4310981be0586f63439f460 | 取り消し （中身なし） | 0.00 | 0.00 | 0.915 |
| plume-mainnet | 0xc0c30af2b3b025e23d83a657d2a5bf51ca1171bf25b6ba24bb708784207ff8b7 | wsrUSD／USDC.e | 0xb68ad561214b1b4abc0ba0649c2afc622bb7f503 | 取り消し 0xd957b595 | 0.00 | 0.00 | 0.915 |
| plume-mainnet | 0x47994b98c35ff54b5c9e6375adceb7fe687808fb4d69eae830a695ce491fa9a9 | sdeUSD／USDC.e | 0x3d49b5f702218d0dedd12f200aef7ff3926d0434 | 取り消し 0xbc97cdd2 | 0.00 | 0.00 | 0.915 |
| plume-mainnet | 0x37cd54128e3f569e97c8dcd2bdf60ea7737a188bd9b950adb35089de38813855 | xUSD／USDC | 0x6089f561cc50572c1b9412f3d437bf58169391e8 | 取り消し 0xbc97cdd2 | 0.00 | 0.00 | 0.915 |
| plume-mainnet | 0x2699703478543b99baebe28d8fbab6696a0dbeb0675914bb82cc890073524b6e | mMEV／pUSD | 0x49a7e46ee8e049332ab83490f70b4d2bb60cbbe0 | 取り消し 0xbc97cdd2 | 0.00 | 0.00 | 0.915 |
