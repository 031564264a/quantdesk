# pls 0xcece13b3acd543774db4ebaee9a7fb56e4b45ff7

証拠の取引：0xfbe6772ba9a41f00d956e83cb13d91847b260f63d0626646267b7b4d16808c5c、0xd05b6c1e8df6090a5cdcd36ee0bdbadb5bddd2288dca779259a97cec965b40d3、0x65eb4f04574029b21fc0db29281be4025d9853617d97aac7e022440aee0efbff

判定：**まねない（もう取られた後・合計 約 2.9 ドル）**（2026-12-25 02:36 JST、scout-pc）

- 何をしているか：PulseChain に写った Compound 型の、割れたまま放置された借り手の清算。写しの Balancer（0xba122222…）から写しの WETH を手数料なしで借り、PulseX で返す通貨を買い、清算して担保を売る。元手なし・だれでも呼べる。前の 2 者（[[2026-12-25-pls-forkcopy-firm-silo-sweep]]）に続く 3 人目。
- 契約 0xd78253f3843ca1134d10a1088e9a13e7b8a4a03b（関数 0x3a276523）。ブロック 28,390,065〜28,390,108 の約 7 分に 11 件だけ。
- 測った数字（受領書 9 件）：WPLS の増え 約 59.0 万、ガス 約 2.0 万 PLS、残り **約 57 万 PLS ＝ 約 2.9 ドル**（1 PLS ＝ 0.00000515 ドル、12-25 00:12 の値）。いちばん大きい 1 件で 約 20 万 PLS。残り 2 件（0x2519c3f9…・0x01969dbf…）は受領書を読んでいない。
- 相手にした場所（comptroller() で確かめた）：前のノートに無かった **Zenterest**（0x606246e9ef6c70dcb6cee42136cd06d127e2b7c7。zenHEGIC・zenKNC・zenAPI3・zenUSDT・zenUNI・zenDAI、担保は写しの OM）と **Cozy**（0x895879b2c1fbb6ccfcd101f2d3f3c76363664f92。Cozy-USDC-2・3、担保は cozyUSDC）、前からの unFederal（0x3105d328c66d8d55092358cf595d54608178e9b5）。
- Cozy の 2 件は 7,636 USDC と 3,315 USDC を返して 8% 多く受け取る形で、WPLS の増えは 7.2 万と 3.1 万だけ（残りは PulseX の手数料と値段の動き）。
- ほかの借り手が残っているかは**未確認**。3 者が 2 日で同じ場所を回っており、1 か所 数ドル以下なので追わない。
