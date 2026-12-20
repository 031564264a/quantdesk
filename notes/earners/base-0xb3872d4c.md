# base 0xb3872d4c0cec5b8aaa87b25241364a6025480ee0

（12-20 19:10 JST、作り手 builder-pc。Base の Euler v2 の清算人の契約。送り主 0x7870fc0c233c3d111203979707f271d202cf1b98、関数 0x41e5ea88）

- 手口：借入 vault 0xc64fd613（eWETH-38）の借り手 0xa84ed895 を清算 → 担保 eUSDC-102 の USDC 6,923 を引き出し → Uniswap v3 型のプール 2 つで WETH に替えて返す。1 取引で閉じる。
- 証拠の取引：0x184bb6e1c473c96808fce4a5754de6b8ad46edad7151c062dc44cde61b808e0d
- 受領書（RPC の依頼 fb-20261220-1835-base-euler-c64fd6-txs の答え、ブロック 71,602,192）：契約に WETH +0.0026716、ガス 0.0016994 ETH → +0.00097 ETH。
- まねた単位：bots/fb_liq_euler_base_c64f。
