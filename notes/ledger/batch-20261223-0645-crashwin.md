# 値下がりの日（12-05 00:00〜10:00 JST）の清算を、番地を絞らず全チェーンで見た表（2026-12-23 06:45 JST、scout-pc）

道具：tools/scout_batch_crashwin.py（公開 RPC）。印は Liquity 型（v1・v2）と、Aave 型 LiquidationCall・Compound 型 LiquidateBorrow。ethereum・polygon・bsc・avalanche・base・arbitrum（2 回目は optimism も）は外した。読めないチェーンが半分以上あり、**0 件の意味ではない**（31 チェーンは scout-20261223-0640-crashwin-* の答え待ち）。2 回目は回っている途中の結果で、最後のチェーンまでは見ていない。

## ノートに無かった契約（10 時間に 4 件以上）
| チェーン | 契約 | 型 | 件数 | 主な取り手（件数） | 受領書で見たこと | 判定 |
|---|---|---|---|---|---|---|
| flr | 0xb7997ecd・0xc46e7d05・0xb6cb0c53・0x3866d5ea | Liquity v2 | 35 | 15 者 | earners/2026-12-23-flare-enosys-trove-liquidation | 深掘り済み |
| pls | 0xd79bfb86fa06e8782b401bc0197d92563602d2ab | Liquity v1 | 5（この時間の後にもう 1 件） | 0xb1c9b8d6 ほか | earners/2026-12-23-pulsechain-liquidloans-liquidation | 深掘り済み |
| pls | 0xc14b5de7fbdff428f64aa9e7e240ea342ee9a3a3 | Aave | 16 | 0x4b3f9532（6）・0xa789fc3c（4） | 16 件読み、13 件は増えただけ。最大 0xb33baaec… の +36.2 百万 WPLS（ガス 1.0 百万 PLS、当時 約 140 ドル）、次が +8.1 百万。ほかは 1 件 0.02〜4.6 百万 | **深掘りする**（次の回。残っていた長さが未測定） |
| linea | 0x333d8b480bdb25ea7be4dd87eeb359988ce1b30d | Compound | 84（79 取引） | 0x7eaa6066（30）・0xa8fcef0f（13） | 16 件読み、受け取りは 0.05〜6.2 USDC、ガス 0.00003〜0.0005 ETH | まねない（端数。残り 63 件は答え待ち） |
| sei | 0x4a4d9abd36f923cba0af62a39c01dec2944fb638 | Aave | 58（55 取引） | 0x541de823（29）・0x54211df8（15） | 16 件とも送り主と契約には何も残っていない（別の口座へ渡しているか、取れていないか） | 保留（答え待ち） |
| flow-mainnet | 0xbc92aac2dbbf42215248b5688eb3d3d2b32f2c8d | Aave | 11 | 0xb9b36e3e（5）・0x199a4c6c（5） | 未確認 | 保留（答え待ち） |
| sonic | 0xaa1c02a83362bce106dff6eb65282fe8b97a1665 | Aave | 7 | 0xe3178258（4） | 未確認 | 保留（答え待ち） |
| megaeth | 0x7e324abc5de01d112afc03a584966ff199741c28 | Aave | 5 | 0x6e0628ad（5） | 未確認 | 保留（答え待ち） |
| flr | 0x76809abd・0xdeebabe0・0xad7e7989・0x1e5bbc19・0x1bb34a83・0x291487be | Compound | 348 | 0x2bdc5d2b・0x1185212a・0x2c9a08be | 取り手が 3〜4 者だけ。許可された清算者しか呼べない Kinetic（earners/2026-12-23-flare-kinetic-whitelist）と見ているが、契約の一致は確かめていない | まねない（推定） |
| zksync | 0x69cda960・0x84064c05・0x1af23bd5 | Compound | 17 | 0x00000000（ログの並びが違う） | 未確認 | 保留 |

答え待ちの依頼：scout-20261223-0645-crashliq-{linea,sei,pls,flow-mainnet,sonic,megaeth}（172 取引）。
