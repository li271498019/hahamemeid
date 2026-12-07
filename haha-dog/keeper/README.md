# Haha Dog snapshot keeper

Production service on the website server:

- path: `/opt/haha-dog-keeper/keeper.py`
- systemd: `haha-dog-keeper.service` (user `hahadog-keeper`)
- local copy of this file: `/workspace/dog-keeper/keeper.py`

This is a Python port of the original bash keeper. The public repo still has the
original script only:

- https://github.com/li271498019/hahamemeid/blob/main/haha-dog/keeper/keeper.sh
- (private repo: `haha-dog/keeper/keeper.sh`)

The production process is this Python keeper, not `keeper.sh`. It was rewritten
so the private key is never placed on a command line (`cast --private-key` is
visible in `ps`), and so snapshots are sent in batches instead of every time
the queue can advance.

## Batch behaviour

The contract can recover a block hash from `blockhash` (256 blocks) and then
from the EIP-2935 history contract `0x0000F90827F1C53a10cb7A02335B175320002935`
for about 8191 blocks (~61 minutes at ~0.45s/block on BSC). The keeper therefore
waits until the oldest live unprocessed queue item's target block
(`commitBlock + SEED_DELAY`) is at least `BATCH_AGE_BLOCKS` old (default 6000,
~45 minutes) and then flushes the whole eligible queue in as few transactions
as possible.

If anything reaches `URGENT_AGE_BLOCKS` (default 7000, ~52 minutes) it sends
immediately, retries, and bumps gas. That leaves roughly 15 minutes (batch) or
8 minutes (urgent) of margin before the history window closes.

## Change the threshold

Defaults live in the unit file `/etc/systemd/system/haha-dog-keeper.service`:

```
BATCH_AGE_BLOCKS=6000
URGENT_AGE_BLOCKS=7000
INTERVAL=30
MAX_STEPS=200
GAS_CAP=2500000
```

To change them without editing the unit, drop a file at
`/etc/systemd/system/haha-dog-keeper.service.d/override.conf`:

```
[Service]
Environment=BATCH_AGE_BLOCKS=6000
Environment=URGENT_AGE_BLOCKS=7000
```

Then:

```
systemctl daemon-reload
systemctl restart haha-dog-keeper
```

`URGENT_AGE_BLOCKS` must be >= `BATCH_AGE_BLOCKS`. Do not set the batch age
close to 8191 (for example 8000 only leaves ~80 seconds of margin).

## Ops

```
systemctl stop haha-dog-keeper
systemctl disable --now haha-dog-keeper
systemctl restart haha-dog-keeper
journalctl -u haha-dog-keeper -f
```

Dry run (no key, no transaction), as root:

```
KEEPER_RPC_FILE=/etc/haha/indexer.env /opt/haha-season1/venv/bin/python /opt/haha-dog-keeper/keeper.py --dry-run
```

Key and RPC list come from systemd `LoadCredential` (`/etc/haha/admin-signer.env`,
`/etc/haha/indexer.env`). They are never copied onto the keeper's disk and must
never appear in logs.
