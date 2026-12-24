# 値段の係が取り消す Aave 型の Pool（調査の表の番地から。2026-12-24 12:16 JST、scout-fable-pc）

仮説：台帳に清算が出ない Aave 型の分家に、値段が押し込み式（Pyth）で止まっていて、「値段を押す＋清算」を 1 取引に入れれば取れる市場が残っている（Core の Colend と同じ形。notes/protocols/core-colend.md）。
測定：調査の表の Lending・CDP の番地 1,898 個（63 チェーン。台帳に無いもの）を tools/scout_batch_staleoracle_survey.py で読んだ。Aave 型の Pool と読めたもの 82、値段が取り消し・係なしの Pool 15、読めないチェーン 6（citrea・filecoin・robinhood・somnia・vc・xdc）。全部の表は notes/ledger/batch-20261224-1216-scout-fable-pc-staleoracle-survey.md。
結論：**取れる市場は 0**。Pyth の StalePrice は 1 つ（HyperEVM）だけで、止まっている通貨は担保にならない設定（LTV 0・清算の境目 0）・借金 0。残りは畳まれた市場か、値段の元が外されたもの（だれも押せない）。単位は作らない。

| チェーン | Pool | 行 | 取り消し | 読んだ中身（eth_call、12:12〜12:16 JST の latest） | 判定 |
|---|---|---|---|---|---|
| hyperevm | 0xc0fd3f8e8b0334077c9f342671be6f1a53001f12（係 0x2a740743fc385197a71f0d1773e419715b88d734） | 番地の係から | UETH・PURR が 0x19abf40e（Pyth の StalePrice） | ブロック 54,721,822。UETH は預け 0.0297・借金 0、PURR は預け 871.5・借金 0、どちらも LTV 0・清算の境目 0。動いているのは WHYPE（預け 619.4・借金 437.6、値段 61.40 ドル）・wstHYPE（35.2・2.0）・feUSD（287・298）・USDXL（64・1.3） | 取れない（止まった通貨は担保でも借金でもない。全体で約 4 万ドル） |
| mantle | 0x7c9c6f5bed9cfe5b9070c7d3322cf39ead2f9492（係 0x6f1b94b8260af71fec42ec61fc354f43fb3d6293） | 番地の係から | USDY が Error("dAPI name not set") | ブロック 104,975,902。USDY は預け 1,090.6・借金 131.8。ほかの通貨も USDC 676・WMNT 685 と小さく、凍結（frozen）の印付き | 取れない（値段の元が外された。押せる人は係の持ち主だけ。USDY を持つ借り手は健全度の計算ごと取り消しになる） |
| gnosis | 0x5e15d5e33d318dced84bfe3f4eace07909be6d9c（係 0x062b9d1d3f5357ef399948067e93b81f4b85db7a） | 番地の係から | FOX が中身なしの取り消し | ブロック 49,946,951。FOX は預け 12,816・借金 836（凍結）。全体は WXDAI 15,732・sDAI 15,205・USDC 7,516 など約 4 万ドル | 取れない（小さい。FOX の値段の元が止まっている） |
| gnosis | 0x207e9def17b4bd1045f5af2c651c081f9fdb0842（係 0x80e08a2042f4135f6ca72ba2fd0e7caeb2ee30ef） | 番地の係から | STAKE が中身なしの取り消し | 全通貨の最後の更新が 2022-03（1647349xxx）、現金 0、借金が預けの数倍（WXDAI 預け 798 万・借金 3,789 万） | 触らない（2022 年に悪用で畳まれた市場の残り） |
| bsc | 0x503fba251cdc4c06a1eeea4faf89e3fafc5923a6（multiplier） | multiplier（TVL 27,152） | DAI が取り消し | ブロック 141,143,021。全通貨で現金 0、預けの数字が壊れている（WBNB 6,035 億） | 触らない（壊れた市場） |
| bob | 0xf30be9e5ef4359b1c75c3d4e11a5ec16c6515dd5 | 番地の係から | 3 通貨とも 0xbc97cdd2 | 3 通貨とも預け 0・借金 0（最後の更新 2025-08） | 取れない（空） |
| cataclysm-1（Nibiru） | 0x7e76506a31215a7ac6cb91ebd8d4abd345c52158 | 番地の係から | stNIBI が取り消し（値段の名前が古い） | 全通貨が凍結、借金は WNIBI 529 枚だけ | 取れない（空に近い） |
| fantom | 0x794a61358d6845594f94dc1db02a252b5b4814ad（Aave V3） | 番地の係から | 10 通貨とも取り消し | ブロック 124,499,063 で getReserveData も答えなかった（公開ノード）。預け・借金の額は未確認 | 保留（未確認。値段が全通貨で読めないので清算は通らない見込み） |
| arbitrum | 0xe1ee45db12ac98d16f1342a03c93673d74527b55 | 番地の係から | 1 通貨が Error(string) | 12-23 21:35 の llama-20261223-2135-unseen-lending-3 で判定済み | 済み |
| base・bsc | radiant-v2 の 0xd111c7da…・0x486a97dd… | radiant-v2 | 1 通貨ずつ取り消し | 11:50 の判定（実装が差し替え済み）と同じ系統。中身は読んでいない | 済み（取れない） |
| arbitrum | 0x75f805e2fb248462e7817f0230b36e9fae0280fc（themis-protocol、TVL 2 ドル） | themis-protocol | 14 通貨とも取り消し | 中身は読んでいない | 取れない（TVL 2 ドル） |
| arbitrum・base・bsc | aimstrong の 3 番地 | aimstrong（TVL 16〜74 ドル） | 値段の係なし | — | 取れない（空） |

残りの 67 Pool は全通貨の値段が読めた（動いている）。

- この見方で分かったこと：調査の表の番地 1,898 個のうち Pool にたどれたのは 82（4%）。残りは Compound 型・Morpho・金庫・トークンで、この読み取りには答えない。Compound 型の「値段の係が取り消す」は別の読み取り（oracle() → getUnderlyingPrice）が要る。
- Colend（Core）の Pool 0x0CEa9F0F… は、調査の表の番地からはたどれなかった（表の番地が別の契約）。手で足した Pool はこの道具では拾えない。

## 追記 12:36：値段が読めて、番地がノート・bots に無い Pool を借金の額で並べた
値段が全部読めた Pool 76 個（上の表の 67 と数え方が違うのは、同じ番地が別チェーンにあるものを分けたため）のうち、番地の頭 8 桁がノート・bots に無いもの 27 個。通貨ごとの借金 × 値段（eth_call、12:31 JST）：
- 1 位 plume-mainnet 0xb8fcefbb1c92ae7b41eee40ebc91c810836fac46：借金 約 56,800 ドル、割れた借り手 852 人。ただし 7 通貨が停止中で清算できない（ledger/plume-main-0xb8fcefbb）。
- sonic 0x4de3e7e8…（polter-finance）：最後の更新が 1761795304（約 14 か月前）で止まった市場。fantom・base の polter も同じ系統（base は借金 376 ドル）。
- base・bsc の radiant-v2 の 5 Pool：借金は WBNB 2.35・ZRO 3,433・AERO 1,649・USDT 820 など、1 Pool 約 900〜2,200 ドル（値段の桁が Pool ごとに違い、合計は未確認）。
- 残り（goat・tko・core・btr・iotex・arbitrum・bob・scroll・sei・sonic・kaia・hemi・hyperevm 0x8cc02b04…）：借金 0〜898 ドル。hemi 0xfeace246… は 13 通貨とも凍結・借金 0。
- 読めなかったもの：ethereum 0x7937d479…（Aave v2 の AMM 市場。通貨 23 個で 1 回 60 呼び出しを超えた）、fantom 0x867faa51…。
結論：台帳に出ていない Aave 型の Pool に、借金の大きい動いている市場は無い（最大でも 約 5.7 万ドルで、止められている）。
