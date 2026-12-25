# llama_survey：候補つきの行のうち番地がノートに無いもの（2026-12-25 16:50 JST、scout-fable-pc）

index.json：2 巡目（chains_done_this_round 0／613、current Ethereum、protocol_rows 18,651、list_rows_seen 18,412、protocols_with_candidates **142**（前の回 139））。
候補つきの行で、送り主か呼び出し先の番地がノート・bots に無いもの 16 行（重なりを除くと 6 組）。TVL の順に読んだ（公開 RPC。送り主あての Transfer を 9,000 ブロック × 4 区間、受領書 5 件）。

| チェーン | 行（TVL） | 送り主 → 呼び出し先・関数 | 受領書で見えたこと | 判定 |
|---|---|---|---|---|
| ethereum | everything（8,493 ドル） | 0x6ec987ae9307e7950fcf27e204bcea36e39c059a → 0x439d61c2f08a1afce89ae3063397bfdb4adb8373・0xf953cec7 | 橋の出口の受け取りの形（USDT を受け取るだけ・2 回）。ログ 4 区間は予算切れ＝**未確認** | 取れない（自分の資金の受け取りとみられる） |
| ethereum | hector-treasury（0。番地の 1 つは Convex の Booster 0xf403c135…） | 0x0cd7e1660d63a6aebda782a2eb7f2875716ac3e8 → 0x4a7c6493…・0x0837e20d…・0x212589b0…（0xd41ddc96・0xd6bda0c0） | 36,000 ブロックに 103 取引。0xde19acd7217affdaece7e42636240659ddbcb6314e9bdaf6dd7545fbe6b0af6a：送り主に crvUSD +9,479、0x1d165012dd25f4f040b485f119014008d94d9b2d50a8b48cd533bfaef351ca96：crvUSD −48,359・sUSD +45,920（預け替え）。呼び出し先は送り主ごとの入れ物で、CRV などの報酬が入れ物に入る | 取れない（自分の元手 4〜5 万ドルの預け入れ・引き出し・報酬の受け取り＝own_funds） |
| ethereum | keellabs・velora（0） | 0x735920f0030a0947df81d062c70696c146fca29d → 0xd393b1768d60d46e25e4c0a1af73305756c9a840・0x656e1c4d03312e11fec13a5d57d8861741ac2eec・0x53f8b303 | 0x35f41ea3eafab24453f02882deb48ba5a420d66ed282af4a0ebcdaf2716a9a98：通貨の契約から自分あてに 902,470 枚を受け取るだけ（2 回） | 取れない（自分の割り当ての受け取り） |
| ethereum | keellabs・velora（0） | 0x502dea9e35a87f65f534c330f8e74bf145d0724e → Uniswap v3 の NPM 0xc36442b4…・multicall | 読んでいない（NPM の multicall で WBTC・USDT を受け取る＝自分の持ち高の手数料の受け取りの形） | 取れない（未確認） |
| ethereum | keellabs（0） | 0x87e5df13c03f34bdffbb0328c0bab72d9eb10ac6 → 0x46a15b0b27311cedf172ab29e4f4766fbe7f4364・multicall | 読んでいない（同じ形） | 取れない（未確認） |
| arbitrum | createmytoken（4 ドル） | 0x6d122ea768ee5d036cb176fd47624baac218a5b7 → 0x8a89226ada… | 読んでいない（TVL 4 ドル） | 取れない（小さい） |

まとめ：**取り手あり 0・作る候補 0**。新しく増えた 3 行は、どれも自分の資金・自分の割り当ての受け取りだった。
候補の無い行の理由の内訳は数え直していない（index.json の by_reason のまま）。
