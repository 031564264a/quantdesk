# gnosis 0x1e3a7ad5590c50b2d723c9808167bbe2044112fb（scout: ds_scout_liq_aave_wide、2026-12-20 18:15 JST 更新）

- 手口：Aave v3 互換の清算（LiquidationCall）を実行。利益＝receipt の送信者宛 ERC20 純増×実価格−実測ガス（呼び出し先 0xa838e43a6abf56915caf1b6c91e2fe32cc56de12）
- 直近24時間：17 回、推定利益 579.236037 ドル、平均ガス代 6e-06 ドル
- 速さ勝負：unknown
- 証拠の取引：0x23a649545c9978aeec50dbfe5a046608c1118babc143bee637d22cd4d130200c, 0x947ba72e31e882eac1b93d794ba624f0836b4dcb9d90354954f02c3b1cd89bfe
- 出典：scout 単位 ds_scout_liq_aave_wide の自動記録（判定役が確かめる前の数字。u_earner_verify が receipt で検証し、u_copy_replay が自分から出したらどうなるかを試す）

## 受領書で確かめた中身（2026-12-20 19:00 JST、scout-pc。答え scout-20261220-1850-gnosis-1e3a7ad5＝サーバーの中継 research レーン、answered_at 18:15 JST を python で読んだ。RPC は自分で呼んでいない）
- 測った数字：
  - 0x23a64954…（ブロック 49,882,747、ガス 11,501,128、成功）：LiquidationCall 1 件（Pool 0xfb9b4965…、借り手 0x309ccbc9…、返済 USDC 3,420.60、担保 0xd3dff217… 3,762.17 単位、記録上の liquidator＝0x10497611…）。送り主 0x1e3a7ad5 に USDC +52.158。ガス代 2.2e-10 xDAI。
  - 0x947ba72e…（ブロック 49,883,001、ガス 12,690,226、成功）：LiquidationCall 1 件（借り手 0x5f7b30c4…、返済 WXDAI 2,500、担保 0xd3dff217… 2,750.06 単位、liquidator＝0x10497611…）。送り主に USDC +14.902。ガス代 1.1e-05 xDAI。
  - どちらも 0x10497611… から約 20 種類の 18 桁のトークン（1〜5.3 単位ずつ）が外へ出る。ログ 387・390 件のほとんどはこの配り出し。→ 担保 0xd3dff217… は**不動産トークン（RealT 系の見込み）の束**で、0x10497611… がほどいて売りさばき、USDC だけが送り主に戻る形。
  - 呼び出し先は毎回新しい契約（0xa838e43a… selector 0x0b466c91、0xe32fb4c0… selector 0x95dff519。どちらも uniswapV2Call 0x10d1e85c・executeOperation 0x1b11d0ff を持つ＝フラッシュで返済額を借りる形）。送り主の nonce 9。前の清算（12-17、送信者 0x5c5baf14 → 0x78138875 → 0x10497611）と同じ 0x10497611 を通る。
- 読んだ（推定）：利益率は返済額の 0.6〜1.5%。手元に残るのは USDC だけ（CASH の条件は受領書の上では満たす）。ただし 0x10497611 が誰でも呼べる係か、同じ運営者の専用か、ほどいた不動産トークンを誰が買っているかは**未確認**（依頼 scout-20261220-1840-gnosis-1e3a7ad5-names の答え待ち）。
- 判定：**保留**。0x10497611 が専用なら、担保の不動産トークンを自分で受け取ることになり、送金の許可リストで閉じ込められる危険が高い（sUSDX と同じ形）＝まねない。誰でも呼べる係で USDC だけが戻るなら、フラッシュローン＋その係の呼び出しで 1 取引で取り消せる形になる。

## 契約名の答え（19:05 JST、依頼 scout-20261220-1840-gnosis-1e3a7ad5-names の答え＝サーバーの中継 research レーン）
- 0xd3dff217…（担保）：name「RealToken Wrapped USD 01」・symbol RTW-USD-01（コード 680 バイト＝代理の契約）。
- 0xf3220cd8…：「RealT RMM V3 RTW-USD-01」（armmv3RTW-USD-01、担保の aToken）。0xed56f76e…：「RealT RMM V3 USDC」。
- Pool 0xfb9b4965…・清算の係 0x10497611…・0xc759aa7f… は name() が失敗し、コードは 680〜2,400 バイトの代理（中身の実装は未確認）。
- → 市場は **RealT RMM v3（Gnosis）**。担保は RealT の不動産トークンの束を包んだもの。清算すると約 20 種類の不動産トークン（1〜5 単位ずつ）がほどかれて出る。RealT の不動産トークンは本人確認の許可リストのある宛先にしか動かない作りとして知られる（この回は RPC で確かめていない＝未確認）。0x10497611 は RealT 側の代理の契約とみる。
- **判定：まねない（閉じ込めの危険。担保が許可リスト付きの不動産トークンの束で、自分の KMS のアドレス・契約に残れば換金できない。sUSDX と同じ形。CLAUDE.md 2 章の「閉じ込め」の禁止に当たる）。** 同じプールの 12-17 の 0x10497611（notes/earners/2026-12-17-gnosis-0x10497611.md）も同じ理由でまねない。

- **12-23 17:36 取り消し（earner-pc）：「まねない」は誤り。** 係はだれでも呼べ、不動産トークンは係から DEX へ直接送れて手元に来ない。[2026-12-23-gnosis-rmm-discount-liquidation.md](2026-12-23-gnosis-rmm-discount-liquidation.md)、単位は fb_liq_rmm_gnosis。
