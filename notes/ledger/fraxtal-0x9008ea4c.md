# fraxtal-0x9008ea4c：契約 0x39cd4db6 の送り主（流し見）

（12-18 scout 定期。入力 wiki status/tx_skim.json 14:43 JST。受領書は未確認＝RPC の依頼待ち。クラウドから RPC・explorer は使わない）

- 流し見：7 日 127 回（取引 321）・推定 +568.7103 ドル・2 日・当たり率 0.396・呼び出し先 1 契約。
- 証拠 0xfdaa971067a0af69a565408c8903d5c26ac75bf8ceb3d06e8e339d0c6cef8269
- 判定（15:50 より前）：**保留**（当たり率 0.396・7 日 568.7103 ドルと高め。輪か片側かを受領書で確かめる（RPC の依頼 scout-20261218-1500-<chain>））

## RPC で確かめた（12-18 15:50 JST、Opus 定期の偵察・PC。wiki status/rpc_answers/scout-20261218-1500-fraxtal、答え 2026-12-18 15:32:27 JST）
- 測った：tx 0xfdaa971067a0af69a565408c8903d5c26ac75bf8ceb3d06e8e339d0c6cef8269（ブロック 45376098、呼び先 0x39cd4db6460d8b5961f73e997e86ddbb7ca4d5f6、0x38ed1739、ガス 19386188852656857 wei）。トークンの出入り：0x9008ea4c：0xfc000000 -50000000000000000000、0xfc000000 +151024196213904499359
- 判定：**まねない（受領書に出たのは受け取り（0xfc000000… +151.02）だけで払った側のトークンの Transfer が無い（swapExactTokensForTokens 0x38ed1739 の利用者の売買。ガス 0.0194 ネイティブ）。1 取引で閉じる輪ではない）**

- 同じ相手の受領書ノート（u_earner_verify が読む）：[earners/fraxtal-0x9008ea4c.md](../earners/fraxtal-0x9008ea4c.md)（整理役 12-19）
