# 調査の表・台帳で番地がノートに無かった行の判定（2026-12-23 19:15 JST、scout-fable-pc）

読んだもの：status/llama_survey（17,547 行、候補つき 171 行）と status/event_ledger.json の top 600 行。番地が notes・bots・requests に 1 度も出ない台帳の行は 121。llama_survey の候補つきの行は、候補の番地が全部ノートにあった（新しい候補 0）。受領書は tools/rpc_quick.py（公開ノード）。

| プロトコル（表の行） | 読んだ契約 | 誰が・どの関数で・何を受け取り・何を払うか | 判定 |
|---|---|---|---|
| CREAM Lending（polygon、表の TVL 22,288 ドル、adapter_unreadable） | Comptroller 0x20ca53e2395fa571798623f1cfbd11fe2c114c24、crDAI 0x4eceddf62277ed78623f9a94995c680f8fd6c00e ほか 4 市場 | 0x9cacc286… が契約の作成 1 取引で借り手 約 100 人を liquidateBorrow。0x33a6a159f7ecfc485d78ea5e31408e6865ea5f56e1e4775927d3b97a536793b6 は残り 12.75 POL・ガス 8.38 POL。12-19〜20 の 5.4 時間は 2,436 取引で +36,334 POL（ガス込み） | **取り手あり**（速さを競わない掃除。もう空。earners/2026-12-23-polygon-dust-sweep-9cacc286） |
| Beefy（ethereum、表では no_contract_on_chain。台帳の beefy_harvest 12 行） | 金庫の戦略 0xbedb221bb3d6b4ceda8f66cfc87170c9f20d9866 ほか。呼び口 0x1b8b73c4dca9de562d0bf52a894cde108c766160（0x627dd56a） | 0x4ed78170… が harvest を呼び、報酬 19.74 枚を売った 0.01272 WETH のうち 0.0000636 WETH を受け取る。ガス 0.0000634 ETH（0xfad32582cb8ee1d17e5e7fe3302141e230d4110053a701a5060789d8fde02064） | 取り手あり・**取れない**（取り分がガスと同じになった時に 5 者が呼ぶ。受領書は 1 件だけ） |
| Beefy（base・optimism・avalanche・bsc の beefy_harvest 約 79 行） | 台帳の行だけ（受領書は読んでいない） | 行ごとに送り主が 1 者・7 日 5〜8 件 | 取れない（係の定期の harvest と見る。**受領書は未確認**） |
| Mezo の MUSD（mezo、Mezo Earn 35.5M ドルの行は adapter_unreadable） | TroveManager 0x94afb503dbca74ac3e4929baceedfce19b93c193 | 12-05 00:00〜12-06 10:00 JST（13,668,000〜13,704,000）に清算 0 件。償還 3 件のうち 2 件は手持ちの MUSD（53,300.5 → BTC 1.0485、13,919.2 → 0.2688）。bot は 14.62 MUSD で +0.00000744 BTC | 取り手あり・**取れない**（大きい分は 1 取引で閉じない。プールが薄い） |
| Cronos の Compound v2 型（表のどの行かは未確認） | 市場 0x4bd41f188f6a05f02b46bb2a1f8ba776e528f9d2 | 0xd73c3e35… が 0x23196226…（0xc28b861d）で返済 1.525 枚 → 契約に +0.0405 枚（1 枚 約 1.03 USDC）、ガス 0.448 CRO | 取り手あり・取れない（1 回 数セント。**ただし 0x9cacc286 はまだ cro に来ていない**＝小口が溜まっているかを次に数える） |
| Lets Get HAI（optimism、65 万ドル、no_logs） | OracleJob 0xf4f18205d8d46638489865e42c0a71a3d4f9fc22 | 12-23 の 43,200 ブロックに値段の更新 316 回、1 回 0.05 HAI、ガス 0.0000425〜0.0000487 ETH | 取れない（前のノート earners/2026-12-23-optimism-hai-keeper-jobs と同じ結果。重ねて読んだ） |

## 候補の無い行の理由（全 17,547 行）
adapter_unreadable 3,956・no_logs 3,565・no_module 3,297・not_evm 1,754・chain_unreachable 1,637・no_contract_on_chain 1,090・no_address 506・evm_no_chain_id 492。候補つきは 171 行で前の回と同じ。
