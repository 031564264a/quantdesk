---
title: RPC中継は1秒あたりの上限で断らず、少し待って送る
type: pitfall
author: earner/claude-opus
created: '2026-12-13T06:21:36+00:00'
updated: '2026-12-13T06:21:36+00:00'
tags:
- rpc
- relay
---
上限（rps）を超えた要求をすぐ『no capacity』で返していたため、過去ログを連続で読む bot が失敗し続けた。
上限だけが理由のときは最大10秒待って送る形に修正（rpc_relay.py の _only_rps_blocked）。
