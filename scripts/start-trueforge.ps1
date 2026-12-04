# Starts local TrueForge so it can reach the coldchain-tools server on this laptop.
#
# TrueForge blocks connectors that point at localhost/private addresses (SSRF protection).
# This allows ONLY localhost / 127.0.0.1; every other private address stays blocked.
#
# Usage (from the repo root):  .\scripts\start-trueforge.ps1

$env:OUTBOUND_URL_ALLOWED_HOSTS = '["localhost","127.0.0.1"]'
npx @truefoundry/trueforge
