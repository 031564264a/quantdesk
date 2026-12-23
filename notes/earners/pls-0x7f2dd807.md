# pls 0x7f2dd8073cacaeec59b42ec62141ba6cb5541db2

PulseChain に写ったままの Ethereum の貸し借り（unFederalReserve・Rari Fuse の Badger の組）の、放置された借り手の清算（元手なし・だれでも呼べる・速さ勝負でない）。2026-12-24 09:00 JST、scout-fable-api。詳しくは earners/2026-12-24-pls-forkcopy-sweep.md。

証拠の取引：0x0b361ad1e1f911881059ece99055bddd7c233f82394145559d4745e859fae00b

- 契約 0x3e9c37dbda883565493fd36f998df2dd180bc2fa、関数 0x0ba40e14。1 取引で 10 回の清算。
- 受領書（rpc_quick pls、ブロック 28380612・取引の順番 301 番目）：契約に WPLS +1,295,965.17（native に戻す）、ガス 2,873.02 PLS。残り 約 1,293,092 PLS。
- PLS の値段：PulseX の WPLS⇔DAI（Ethereum から橋で来た DAI、組 0xe5604367）の中身から 1 PLS ＝ 0.00000508 ドル（eth_call getReserves、ブロック 28384422）。残り 約 6.57 ドル。
