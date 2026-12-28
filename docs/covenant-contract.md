# The covenant contract

The second flagship demo: a savings circle expressed as one rite with
a declared intent and a checkable contract, sealed on the covenant
ledger only after the contract is kept. Five members bring 100 each.
The circle promises a pot of 500.

## What it does

`examples/covenant_contract.god` declares one power, the seal, and one
intent, to keep the savings circle contract honestly. The
`gather_circle` rite breathes life into the covenant, blesses it, and
reveals what was gathered. Only when the rite returns with every
clause kept does the scroll seal the gathering into
`covenant.chain`.

## The contract

The intent is counsel. The clauses are the checkable half of the
promise, and they bind:

- `REQUIRE members > 0` and `REQUIRE contribution > 0` are weighed at
  the rite's door, before the body runs. An empty circle, or an empty
  hand, never starts the work.
- `ENSURE total IS 500` is weighed as the rite ends, with the names
  the body declared still in scope. The pot must be the promised pot.
- `NEVER contribution < 0` is weighed at both doors, as the rite
  begins and as it ends.

Break a clause and the run fails with `CONTRACT_ERROR`, naming the
rite, the clause, and the values weighed. The seal line stands after
the invocation, so a broken covenant is never sealed. The `--json`
report carries every clause weighed in its `contracts` array, beside
the `intents` array and the `permissions` block.

## Run it

Check the scroll first. It runs nothing:

```bash
godcode check --json examples/covenant_contract.god
```

Run it sandboxed to weigh every clause safely:

```bash
godcode run --sandbox --json examples/covenant_contract.god
```

A sandboxed run binds no ledger, so the seal is spoken but not
recorded and the report's `seals` list stays empty. Run it plainly to
write the seal, then verify the chain:

```bash
godcode run examples/covenant_contract.god
godcode ledger verify
```

Each plain run appends one new block to `covenant.chain` in the
folder you run it from. The block carries a timestamp, so two plain
runs seal two blocks with different hashes. The revealed lines and
the clause records are the same every time.

## The two checks

Each check is kept honest by a test in
`tests/test_covenant_contract.py`:

- **A kept contract passes and seals.** The sandboxed report shows
  every clause passed and the intent aligned. The plain run writes
  one seal, and `godcode ledger verify` attests the chain.
- **A broken contract fails and never seals.** A circle of no members
  breaks `REQUIRE` at the door and the body never speaks. A short
  contribution breaks `ENSURE` as the rite ends. Both runs fail with
  `CONTRACT_ERROR`, and no covenant chain is written.

## What this does not prove

- The seal proves the record was written and the chain is intact. It
  does not prove the members truly brought their contributions. The
  scroll weighs the numbers it was given, nothing outside itself.
- `NEVER` is weighed at the rite's two thresholds in this form, never
  continuously while the body runs.
- Clause words are English in every tongue for now. Tongue
  equivalents are not yet vetted, so this scroll speaks English
  keywords throughout.
- The ledger is a local file. It is tamper evident, not a public
  chain, and anyone holding the folder can delete it whole.

## What comes next

The first flagship demo is the accountable agent in
`docs/accountable-agent.md`. The remaining flagship path is the
first-program path: ten minutes in the playground, from first line to
shared link.
