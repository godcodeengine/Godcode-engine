# The covenant contract.
#
# A savings circle expressed as one rite with a declared intent and a
# checkable contract, sealed on the covenant ledger only after the
# contract is kept. Five members bring 100 each. The circle promises
# a pot of 500.
#
# REQUIRE is weighed before the rite body runs. ENSURE is weighed as
# the rite ends. NEVER is weighed at both doors. Break a clause and
# the run fails before the seal line is reached, so a broken covenant
# is never sealed.
#
# Check it, then run it sandboxed to weigh every clause:
#   godcode check --json examples/covenant_contract.god
#   godcode run --sandbox --json examples/covenant_contract.god
#
# A sandboxed run binds no ledger, so its seals list stays empty.
# Run it plainly to write the seal into covenant.chain, then verify
# the chain:
#   godcode run examples/covenant_contract.god
#   godcode ledger verify
#
# See docs/covenant-contract.md.

BEGIN CREATION
  DECLARE PERMISSION TO SEAL THE COVENANT

  DECLARE INTENT "keep the savings circle contract honestly" ON gather_circle

  DEFINE RITE gather_circle(members, contribution)
    REQUIRE members > 0
    REQUIRE contribution > 0
    ENSURE total IS 500
    NEVER contribution < 0
    DECLARE total AS members * contribution
    DECLARE covenant AS contract("savings circle")
    BREATHE LIFE INTO covenant
    BLESS covenant
    REVEAL("{members} members each brought {contribution}.")
    REVEAL("The circle gathered {total}.")
    RETURN total
  END RITE

  DECLARE gathered AS gather_circle(5, 100)
  SEAL "savings circle gathered {gathered}"
  REVEAL("The covenant is sealed.")
END CREATION
