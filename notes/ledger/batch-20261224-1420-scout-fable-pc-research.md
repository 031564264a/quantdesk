# research の単位の新しい取引 30 件の仕分け（2026-12-24 14:10〜14:20 JST、scout-fable-pc）

- 仮説：止めた調査用の単位（research: 1）の候補に、受領書で差し引きがプラスの相手がいる。
- 測定：132 本を見た（結果に取引なし 90 本）。拾った取引 307 件、ノートに無い新しい 30 件（8 チェーン）を tools/rpc_quick.py（公開 RPC、14:12）で全部読んだ。
- 結論：まねできる相手 0。CoW の決済 8 件（登録された解き手だけ）、両替 15 件（在庫の売り買い＝inventory）、片側だけの受け取り 5 件は着金・端数・値段不明、増えない 2 件。notes/earners には足さない。

| チェーン | 取引 | ブロック | 送り主 | 呼び出し先 | 関数 | 形 | ガス(native) | 判定 |
|---|---|---|---|---|---|---|---|---|
| arbitrum | 0xbe14a1c0ad4cfa83e8b52122b59c3949a8cc32f78832771a0e2d53624ff1f3e2 | 536185900 | 0xab6e6cbe | 0x81d40f21 | 0x57ecfd28 | 送り主に片側の受け取り | 3.1e-06 | まねない（CCTP の着金 0x57ecfd28、8,328 USDC は自分の送金） |
| bsc | 0x29618656eaf995c94be1b116f8dfe6f56b5850a5917773c57c91aef50be39084 | 141157280 | 0xc0ca34ef | 0x10ed43c7 | 0x5c11d795 | 送り主の両替 | 7.72e-06 | まねない（inventory） |
| bsc | 0x702223cc4867ae5e9385e734fd735a2681a014b6f5195aa32d2b23cf41890305 | 141153126 | 0x7e830f94 | 0x69460570 | 0x14d08fca | 送り主の両替 | 0 | まねない（inventory） |
| bsc | 0x8582deeaf7fb943b806a8a84c66a626e68d78548462f61419cd24e4c42bd4cd8 | 141157277 | 0x951ea3e3 | 0x1de460f3 | 0x4d819a2a | 呼び出し先に片側の受け取り | 6.17e-05 | まねない（1 件・WBNB 1.5e-7 か無名トークンの持ち出し） |
| bsc | 0xcf32a58f39c16b1b285bec300694a384bb4a93427fa46ab37e9b5d72ae011d61 | 141157281 | 0xec241cc3 | 0x95a5e32f | 0xcac6d22d | 呼び出し先に片側の受け取り | 0 | まねない（1 件・WBNB 1.5e-7 か無名トークンの持ち出し） |
| ethereum | 0x33105963b95dee665875c310cd1f7a8b2a1c415fa19c83a5c8e622e6271d3f13 | 26697653 | 0x2a246c8e | 0x9008d19f | 0x13d79a0b | CoW の決済 | 3.17e-05 | まねない（解き手は許可制） |
| ethereum | 0x4290cb481ec0bbc7ebf3addccc2c66f070d519014ae13b62fecea6e57f2ee5ae | 26697627 | 0xa7842153 | 0x9008d19f | 0x13d79a0b | CoW の決済 | 3.55e-05 | まねない（解き手は許可制） |
| ethereum | 0x44e29633db3ffd6545539c8fc02012f133a49c0f8cec444433b3de84121ad240 | 26697722 | 0x2a246c8e | 0x9008d19f | 0x13d79a0b | CoW の決済 | 9.48e-05 | まねない（解き手は許可制） |
| ethereum | 0x911d04562d7dbb22673daeba4aeb018eea12d240f93b5bc7779be0e1aa17d64b | 26697621 | 0x49406f6d | 0x9008d19f | 0x13d79a0b | CoW の決済 | 3.81e-05 | まねない（解き手は許可制） |
| ethereum | 0xbbe6f70fb7c29b12dc981815518c29c56cb7923502db693668969fb228076d38 | 26697629 | 0x49406f6d | 0x9008d19f | 0x13d79a0b | CoW の決済 | 3.62e-05 | まねない（解き手は許可制） |
| ethereum | 0xc0ba37f5c7a907f09f658ad14a10edac9ac6a614c4a8d9e1c198c840a25d1981 | 26697647 | 0xa7842153 | 0x9008d19f | 0x13d79a0b | CoW の決済 | 8.47e-05 | まねない（解き手は許可制） |
| ethereum | 0xce7cf955b4229b1010d5e17880d79e5ede35d6ceecd60eedc56ea588f4f9b7fc | 26697642 | 0x1b2e668d | 0x9008d19f | 0x13d79a0b | CoW の決済 | 7.27e-05 | まねない（解き手は許可制） |
| ethereum | 0xe5d24c5e5fca7a617f06e4d3b8626280ab96622accc976774556585e2fdaf9c4 | 26697626 | 0x1b2e668d | 0x9008d19f | 0x13d79a0b | CoW の決済 | 7.61e-05 | まねない（解き手は許可制） |
| gnosis | 0x6d5ad9f701676b198567627f233b2ce530350c6ef2e6a32cf8a2f2f86cc8c8d2 | 49947673 | 0xe0f7e4fc | 0x259d7496 | 0x6e85629f | 送り主に片側の受け取り | 2.99e-07 | まねない（端数か着金） |
| linea | 0x1e8413df4b16124f7d397f76d6aa6a51fedc37c2c02f79521007eae5e4fc49ae | 32976132 | 0xffffc97b | 0x8be024b5 | 0xa026383e | 送り主の両替 | 1.35e-05 | まねない（inventory） |
| linea | 0x89e9b7b2122dbe78bfda3b2dc2a5c8eb4a716ca53fa26c6b3cf1da1b7dc65be1 | 32976341 | 0x9452ed6d | 0xc2a1947d | 0xd7570e45 | 送り主の両替 | 9.2e-06 | まねない（inventory） |
| linea | 0x951f633b0c593d39e01cb1f93e5d7a672466c5064d0906c404ca08fff010f855 | 32976131 | 0xffffc97b | 0x80e38291 | 0x2cc4081e | 送り主の両替 | 1.7e-05 | まねない（inventory） |
| linea | 0xc6238d0d7d8efa9d4af205ece7b3ab1f5261f3421484e1944da5d1de83c6d753 | 32976212 | 0xf572d207 | 0x6131b5fa | 0xe21fd0e9 | 増えない | 1.12e-05 | まねない（増えない） |
| linea | 0xe5dc174cf64d3a1a05ccc7977a261b5ad66e3d0d6aeb55966af0b409396df057 | 32976276 | 0xe3e2a2d1 | 0x2abf4690 | 0x02751cec | 送り主の両替 | 7.87e-06 | まねない（inventory） |
| mode | 0x70d484750e2decbe38e0237c11dd07bf0ddc5ec47b89544d38f52caf0916b4cc | 48959496 | 0xac775f18 | 0xe4089b64 | 0xbfc5505a | 送り主に片側の受け取り | 2.34e-08 | まねない（端数か着金） |
| polygon | 0x1e97884b438ee5e7420fe8399fe7f95e7f2d6e38554a5fdd63f400c29c60f3e3 | 99540942 | 0xc02a11f7 | 0x62d372ba | 0x752a0069 | 呼び出し先に片側の受け取り | 0.21 | 保留（値段不明・1 件） |
| polygon | 0x9d23119b3e82ff54987f3ffc0b57921ec8aad4a81a9d49f6f20a1ab4f806109f | 99583925 | 0xbcbef382 | 0x10cd76ad | 0xd598fc7a | 増えない | 0.386 | まねない（増えない） |
| sonic | 0x277e6a78ab843d1b62ff77e4a8d061ba9be22e1c88427f0dcd4155adce66fa0f | 84541126 | 0x86de987c | 0x9282a6c6 | 0x414bf389 | 送り主の両替 | 0.00883 | まねない（inventory） |
| sonic | 0x39258e4d223cb39154573b36bcf77da00600dd2aa6c57bb092a02b416cadf083 | 84540831 | 0x0c56d614 | 0xe4ba0871 | 0xc67fe489 | 送り主の両替 | 0.0116 | まねない（inventory） |
| sonic | 0x43c76d4345137fb8e8eb4e68712a46d82fe9a7c45fab1126f58d1ddef96b40a0 | 84540957 | 0x0c56d614 | 0xe4ba0871 | 0xf59a7099 | 送り主の両替 | 0.0128 | まねない（inventory） |
| sonic | 0x490d4ac7940fcc773a7f015e6aa006cdf93e926d5f538c660111bf9f79bd2e7e | 84540957 | 0x86de987c | 0x9282a6c6 | 0x414bf389 | 送り主の両替 | 0.00883 | まねない（inventory） |
| sonic | 0x87a0ee9ad6d5139688d339d73c6c5459eaa404446ca7ea26e597937048f16f55 | 84540952 | 0x86de987c | 0x9282a6c6 | 0x414bf389 | 送り主の両替 | 0.00883 | まねない（inventory） |
| sonic | 0x91f4185e48d63ecfdba7e9a1dc0300e351340393bf5edd23c65faee217d43c00 | 84540952 | 0x0c56d614 | 0xe4ba0871 | 0xf59a7099 | 送り主の両替 | 0.011 | まねない（inventory） |
| sonic | 0x9bf4dc28d9bdbb00bd60c978d3d298db7c045d73b969b45b2942f61b4d7965d8 | 84540833 | 0x0c56d614 | 0xe4ba0871 | 0xc67fe489 | 送り主の両替 | 0.0115 | まねない（inventory） |
| sonic | 0xde618326a874d248188bd88190e7724ea80f86abff0f70379e267a278b0f72cc | 84541127 | 0x86de987c | 0x9282a6c6 | 0x414bf389 | 送り主の両替 | 0.00855 | まねない（inventory） |
