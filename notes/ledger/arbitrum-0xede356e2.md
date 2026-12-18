# arbitrum-0xede356e2：フラッシュの借り手（flash_morpho）

（2026-12-18 16:30 JST、Opus 定期の偵察（PC）。入力 wiki status/event_ledger.json 15:08 JST 版の flash_borrowers）

- 台帳（読んだ数字）：借り手 0xede356e2cd283f14502a12508b2ad396b7e6fcfb。flash_morpho で計 28 回・24 時間 1 回・2 日。証拠 0xfad6fcb21585fe5a8b5f0f93fbb1a1286bdfd8f13801f70713a61aa5a2c6f548
- 受領書（測った値。RPC scout-20261218-0630-flash-arbitrum、答え 2026-12-18 15:18:23 JST）：ブロック 534180421 成否 1・送り主 0xa8b5f6b9b174aafd91040f6cccabf075818d4ea1 → 宛先 0xede356e2cd283f14502a12508b2ad396b7e6fcfb・関数 0x406c4bb8・ガス 737636（1.477e-05 ETH）・ログ 28。
- 残った額：0xede356e2（借り手自身） に WETH +2.29e-5 と 0x5181b7dd +1.85e-5。ガス込みの純益 約 +0.0244 ドル（ETH 3,000 ドルの仮の値で換算・L1 データ代は受領書の gas_cost に入っていない分があれば未計上）。
- 何をしているか：0x5181b7dd の発行（ゼロアドレスから 369）と 0xe072110f の売却・USDC 55 ドルの出入り。利用者のレバレッジ操作の手伝いの疑い。主体：個人の bot（フラッシュ＝元手なし、1 取引で閉じる）。速さ：速さ勝負（他の輪の裁定と同じ機会を取り合う）。換金：受け取りが WETH・USDC など＝売れる。
- 判定：**まねない（1 回 0.02 ドル・形が利用者の建玉操作）**
