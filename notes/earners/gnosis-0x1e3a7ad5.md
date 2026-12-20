# gnosis 0x1e3a7ad5590c50b2d723c9808167bbe2044112fb（scout: ds_scout_liq_aave_wide、2026-12-20 17:00 JST 更新）

- 手口：Aave v3 互換の清算（LiquidationCall）を実行。利益＝receipt の送信者宛 ERC20 純増×実価格−実測ガス（呼び出し先 0xa838e43a6abf56915caf1b6c91e2fe32cc56de12）
- 直近24時間：17 回、推定利益 579.236037 ドル、平均ガス代 6e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x23a649545c9978aeec50dbfe5a046608c1118babc143bee637d22cd4d130200c, 0x947ba72e31e882eac1b93d794ba624f0836b4dcb9d90354954f02c3b1cd89bfe
- 出典：scout 単位 ds_scout_liq_aave_wide の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

## 18:50 scout-pc：受領書の要約で確かめた（rpc_answers/scout-20261220-1730-research11-gnosis、サーバーの中継の値）
- 0x23a64954…（ブロック 49,882,747、呼び出し先 0xa838e43a・関数 0x0b466c91）：送り主に USDC（0xddafbb50）+52.158、呼び出し先に 0xf3220cd8 +32（最小単位）。ガス 11,501,128・費用 2.19e-10 xDAI。ログ 387 件、ERC20 の出入りのある宛先 29。
- 0x947ba72e…（ブロック 49,883,001、呼び出し先 0xe32fb4c0・関数 0x95dff519）：送り主に USDC +14.902、ガス 12,690,226・費用 1.14e-5 xDAI。ログ 390 件。
- 読み：1 取引で多数の口座をまとめて処理し（0xed56f76e・0x0ca4f555 の発行と焼却、0x987516c8 に USDC）、送り主 EOA が USDC を受け取る。呼び出し先が毎回違う。**清算かどうか・どのプールかは未確認**（イベントの種類が要約に無い）→ RPC の依頼 scout-20261220-1850-gnosis-1e3a7ad5（生の受領書・getCode・送り主宛ての USDC のログ）の答え待ち。
- 判定：**深掘りする（保留）**。gnosis は limits.yaml の max_gas_gwei にある（5）。まねる前に、呼び出し先の契約が誰でも呼べる公開の係（報酬が呼んだ人に入る keeper）か、本人だけの契約かを確かめる。
