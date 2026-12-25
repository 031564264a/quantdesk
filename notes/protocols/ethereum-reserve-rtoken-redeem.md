# ethereum Reserve Protocol（RToken の発行・払い戻し）
2026-12-25 10:05 JST、scout-fable-pc。調査の表では Reserve の行に候補が無い（発行・払い戻しの印は読まれていない）ので、RToken の番地を自分で足して読んだ：eUSD 0xA0d69E286B938e21CBf7E51D71F6A4c8918f482F、ETH+ 0xE72B141DF173b999AE7c1aDcbF60Cc9833Ce56a8（印 Issuance・Redemption、ブロック 26,603,939〜26,703,939）。
- 誰が・どの関数で：eUSD は利用者（Zapper 0xc2d0d6c4 の 0x3a3b18e0）が大半、裁定は 0x7fd7babc → 0xdabdc53c（0x02000000）と 0xece82619 → 0xd93a8722（0x23687f94）の 2 件。ETH+ は bot 8 者（0xa88100a9 → 0xaa700e1e、0x17a29f09 → 0xb9114302、0x777cc339 → 0x9fc77f42 の 0x88c1e895、0xf878d9fc → 0x17fdf578 の 0x3a276523、0x112e1223 → 0xb6ded2bf ほか）。
- 何を受け取り・何を払うか（ガス込み）：eUSD の裁定は 1 件 +1.9〜約 3 ドル相当でガス 0.0004〜0.0011 ETH。ETH+ は 1 本 +0.00003〜+0.0016 ETH（ガスを引いた後、残高の差で測った）。
- 判定：**取り手あり（まねない）**。くわしくは notes/earners/2026-12-25-fixed-price-window-venus-reserve.md。
