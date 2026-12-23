# ethereum 0x4ef3de5d92c9d5d49205c3ee16f84a1f538e70f5（Supra の橋 Hypernova の受け口、2026-12-24 07:15 JST、scout-fable-api）

- 何をしているか：Supra チェーンで出た橋のメッセージ（MessagePostedEvent）と証明を届ける関数 0x486359f2。届けた msg.sender に決まった額（0.00045833 WETH、または 約 0.67 USDC・USDT）が金庫 0x4a4b47c6296b20790daf30b529469a46d48c51ad から払われる。
- 個人の bot かプロトコルの係か：送り主 3 者（0x2606094d・0x34d18abe・0xc6ce8a74）。係とみられるが、無関係の番地からの eth_call も通る＝だれでも呼べる。
- 速さ勝負か放置か：放置。届けられる状態で 3,600〜6,048 秒残っていた（3 件）。
- 元手：不要（ガス代だけ。約 49 万ガス）。換金：受け取りが WETH・USDC・USDT。
- 受領書 9 件：残り +0.0000097〜+0.00033490 ETH（1 件 約 0.01〜0.5 ドル）、1 日 約 0.5 ドル。
- 判定：**保留**（小さい。Supra 側の印と署名を取る道具が要る）。earners/2026-12-24-ethereum-supra-hypernova-relay。
