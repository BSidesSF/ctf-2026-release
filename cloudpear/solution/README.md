# cloudpear

## Summary

`cloudpear` is a hosted web challenge that compares three signals against an OG
Firefox 4 baseline:

- User-Agent hash
- HTTP JA4H
- TLS JA4

The intended solve is to reproduce the browser fingerprint closely enough to
pass all three checks and reach the flag page.

## Local Validation

The solution directory keeps the local validation stack from the source repo:

```bash
cd challenges/cloudpear/solution
python3 e2e.py
```

That will:

- build and start the challenge service plus the Firefox 4 browser container
- verify the legacy browser reaches the congratulations page
- verify a spoofed modern client still fails

## Deployment Notes

- The challenge is now stateless across requests. Flow state lives in signed
  tokens plus per-flow proof cookies instead of pod-local memory, so it can run
  with more than one replica. The checked-in manifests now use `replicas: 2`.
- Inside each pod it still uses multiple worker processes, and by default it
  sizes those workers to the CPUs available to the process. `WORKER_PROCESSES`
  can still override that if needed.
- The metadata uses `protocol: https` with `use_http_loadbalancer: false`
  because the challenge needs end-to-end TLS to observe the client handshake.
- The application defaults to a shared wildcard leaf cert for
  `*.challenges.bsidessf.net` and only falls back to per-host runtime cert
  generation if `ALLOW_DYNAMIC_CERTS=1` is enabled.
- State signing defaults to a key derived from the existing TLS private key, so
  replicas share one verifier without extra secret plumbing. `STATE_SIGNING_SECRET`
  can override that if you want an explicit signing key.
