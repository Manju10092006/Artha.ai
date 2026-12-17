> Historical Dot checkpoint. See [current operations](operations.md) and [release procedure](release.md) before running or deploying Artha.

# Dataset persistence foundation

The new SQLite adapter is **not wired to any endpoint**, does not replace the
bundled sample dataset, and does not implement login. It supports append-only
storage and owner-scoped reads for one service on a durable local volume. Use a
new, dedicated database path supplied by the server, never a request field and
never the existing analytics database. Quotas count logical payload bytes;
SQLite journal, backups, and disk overhead also need capacity.

Integration sequence:

1. Put an authenticated immutable owner UUID on server-side request context;
   resolve it from a verified issuer/subject mapping. Do not accept an owner
   UUID from a header, query, request body, or browser state.
2. Cap request bytes before reading a body into memory. Validate the upload's
   actual format and size before calling create; the storage layer checks
   size, not CSV or spreadsheet structure.
3. Resolve every later analysis or download by owner UUID and dataset UUID in
   one lookup. Missing and wrong-owner IDs must get the same not-found response.
   Parse into per-request or scoped storage; never change the global sample or
   shared query state.
4. Before enabling private data, define retention/deletion (including backups),
   quotas, recovery tests, audit events without row data, and privacy settings.
   Use a private directory on an encrypted durable volume and test restart
   persistence. Do not use ephemeral host storage or shared network SQLite for
   horizontal replicas. For multiple replicas, replace this adapter with an
   explicitly approved shared database/object-store design that preserves the
   same owner boundary.

Run the synthetic suite from the repository root:

```sh
python -m unittest discover -s tests -p test_owner_dataset_store.py -v
```
