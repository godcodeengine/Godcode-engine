# Real-world examples

Small scrolls that show God Code doing ordinary work: reading files,
parsing JSON, calling an API, and writing dated reports. Every one of them
runs as-is. Just pick one.

## The examples

- `examples/accountable_agent.god`. The accountable agent flagship demo: an agent given exactly one folder, `examples/accountable_agent_data`, and nothing else. It declares one read permission, fingerprints every file, and reports the count. Read its manifest first, then run it sandboxed with the one host grant. See `docs/accountable-agent.md`.
  `godcode permissions examples/accountable_agent.god`
  `godcode run --sandbox --allow-read examples/accountable_agent_data examples/accountable_agent.god`
- `examples/covenant_contract.god`. The covenant contract flagship demo: a savings circle as one rite with a declared intent and REQUIRE, ENSURE and NEVER contract clauses, sealed on the covenant ledger only after the contract is kept. Check it, weigh every clause sandboxed, then run it plainly to write the seal. See `docs/covenant-contract.md`.
  `godcode check --json examples/covenant_contract.god`
  `godcode run --sandbox --json examples/covenant_contract.god`
  `godcode run examples/covenant_contract.god`
- `examples/file_reporter.god`. Walks a directory, lists every file it finds, and reveals a total. Shows off the file builtins (LIST_DIR, READ_FILE, FILE_EXISTS).
  `godcode run examples/file_reporter.god`
- `examples/sales_summary.god`. Reads a JSON sales ledger from `examples/data/sales.json`, computes totals and averages, and writes a plain-text summary to `examples/data/sales_report.txt`. Shows off JSON parsing, WHILE loops, and file output.
  `godcode run examples/sales_summary.god`
- `examples/rest_client.god`. A REST API client. Fetches the public JSONPlaceholder user directory with HTTP_GET, parses it with JSON_PARSE, and reveals one line per user. If the network is down it degrades gracefully and the scroll still exits 0.
  `godcode run examples/rest_client.god`
- `examples/daily_report.god`. A dated daily report generator. Prints a headline like "Daily summary for September 24, 2026", formats a task list with a rite, and closes with done-vs-pending counts. Shows off rites, WHILE loops, interpolation, and the date builtins.
  `godcode run examples/daily_report.god`


## A story to play

- `examples/market_day_story.god`. Market Day, an interactive story. Edit the three choices at the top (the river or the road, help or hurry, yams or cloth), run it, and Ada's walk to market changes with you, ending on one of three endings. Leave a choice as `"fate"` and the lots decide. The same story is told in Nigerian Pidgin in `examples/market_day_story_pg.god` and in Igbo in `examples/market_day_story_ig.god`. Pure and sandbox-safe, and offered as playground samples.
  `godcode run --sandbox examples/market_day_story.god`

All commands above run from the repo root.

## Notes

- The examples read and write paths relative to wherever you run them, so run them from the repo root. `sales_summary` writes its report to `examples/data/sales_report.txt`.
- `rest_client` needs internet access and plain `godcode run`. Under `godcode run --sandbox` the network is withheld by design, and HTTP_GET raises there.
- Each scroll was verified with `godcode check`, a clean `godcode lint`, and a real `godcode run` before being added.
