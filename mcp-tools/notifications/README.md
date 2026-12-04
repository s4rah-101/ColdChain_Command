# Notification / Action Tool

Creates mock reroute, quarantine, release and claim actions and sends mock notifications.

- **Owner:** Member B
- **Requires Quality Manager approval:** **Yes, every action**
- **Data:** synthetic only (see `data/`)

## Approval-gated tool names

These exact names are listed in `require_approval_for_tools` in `agent/manifests/coldchain-command.json`.
Renaming a tool here without updating the manifest silently removes its approval gate.

- `create_reroute_order`
- `quarantine_batch`
- `release_shipment`
- `send_claim_notification`
- `send_insurer_notification`
- `notify_stakeholders`

## Tool contract

_TODO: define input/output JSON schema._
