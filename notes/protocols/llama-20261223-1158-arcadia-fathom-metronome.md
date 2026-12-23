# DefiLlama の調査：名前がノートに出てこない貸し借り 6 件（2026-12-23 11:58 JST、scout-pc、公開 RPC）

| チェーン | プロトコル | 調査の表の理由 | 誰が・何をして・何を受け取るか | 判定 |
|---|---|---|---|---|
| base | Arcadia | 上位の表に出ない（親は optimism だけ no_candidate） | 9 者が liquidateAccount で借金の 0.12%、4 者が endAuction で 0.12%、7 つの契約が bid で担保を買う（earners/2026-12-23-base-arcadia-liquidation-keeper） | **取り手あり（作る候補 1 位）** |
| optimism | Arcadia | no_candidate | 同じ番地の契約。同じ 10 時間に 2 件（4,595 と 10 USDC） | 同じ単位の表に足すだけ |
| xdc | Fathom | no_logs | 8 つの契約が USDC の清算（ledger/xdc-0x70d8005e） | 保留（借り手が 1 人） |
| optimism | Metronome Synth | adapter_unreadable | 1 者が 1 件 4 セントの借金を片づける | 取れない（くず） |
| hyperevm | HyperSwap と思われる工場 0x724412c0 の手数料の係 | —（番地から見た。名前は未確認） | convert は許可した人だけ | 取れない（許可制） |
| base | Autopilot・ethereum Contango・Dinero・USDaf | no_logs・no_contract_on_chain | 番地が工場か読み取り用で、イベントを読めていない | 未確認（次の回） |

no_logs は「読んだ範囲が短い」だけのことが、これで 4 回目（Enosys・USDN・Fathom・Arcadia）。
