# hyperevm 0x57685c9d77cb356fdb3c1c26e89301d8545ac393

（2026-12-18、builder-pc。Euler v2 の清算人の契約。送り主 0xe40f7de154c04c774b207289b5fed1c3a77984b6、関数 0x88118e0f）

証拠の取引：0x4d482ef52967a16648d62b920d711fa9b152a51a561e40934b54403ad9c594a4

- 受領書（RPC の依頼 fb-20261218-1550-euler-hyperevm、答え 12-18 15:30 JST、中継の research レーン）：ブロック 54159430・成功・ガス 1,015,053・ガス代 0.083943 HYPE（単価 82.7 gwei）・ログ 32。
- 流れ：プール 0x6c9a33e3b592c0d65b3ba59355d5be0d38259285 から USDC（0xb88339cb7199b77e23db6e890353e22632ba630f）1,884.195100 を先に受け取る → Euler の借入 vault 0xf9bb65e113418292d1a3555515fbd64637a0be18（eUSDC-4）に 1,877.134149 を返して清算 → 担保 vault 0x23bf20b4d6e280eaca58826a541c9ee5401bd357 の持分 27.416789 を引き出す（資産 0x5748ae796ae46a4f1348a1693de4b50560485562、名前は未確認）→ プール 0xd727866efc12da4b80ab3c3f9aef90eb80026364 で WHYPE 28.270747 に替える → 0x6c9a33e3 に WHYPE を払う。
- 残った額：清算人の契約に USDC +7.060951。ガス代は HYPE 63.21 ドル（fb_liq_hyperlend_hyperevm の native_usd、12-18）で約 5.31 ドル → 純益 約 +1.75 ドル。
- 台帳（status/event_ledger.json 15:08 JST 版）：vault 0xf9bb65e1 の清算は 13 日で 31 件、清算者はこの 1 者。
- 元手：なし（プールから先に受け取って同じ取引の中で払う）。速さ：ガスの単価がふだん（0.1 gwei）の約 800 倍＝優先料の競り。
- まねた単位：bots/fb_liq_euler_hyperevm_f9bb（paper。notes/fb/2026-12-18-1600-fb_liq_euler_hyperevm_f9bb.md）。
