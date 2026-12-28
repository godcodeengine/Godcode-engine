# Promises: the rules an AI must keep

A person says what an AI may do for them. God Code turns each sentence into one contract clause, and an app weighs every action against those clauses before carrying it out.

```bash
godcode promise "Never spend more than 200. Always ask me first."
godcode promise "Never spend more than 200." --weigh '{"action":"pay","to":"Neo","amount":900,"spent_today":0,"hour":10}'
```

The second command prints `Stopped. You said: "Never spend more than 200".` and exits 1. An allowed action exits 0. Add `--json` for one JSON document. Try it in a browser at [getgodcode.com/promise](https://getgodcode.com/promise).

## Rules it understands

Say one rule in each sentence.

| Rule | Say |
|---|---|
| A limit on one payment | Never spend more than 200 |
| A limit on one day | Never spend more than 500 a day |
| No money at all | Never spend my money |
| Ask before anything | Always ask me first |
| Ask before one kind of action | Ask me before you spend money. Ask me before you send a message. Ask me before you share anything |
| Only these people | Only pay Neo and Mma Dineo. Only message Neo |
| Never this person | Never pay Thabo |
| Never this thing | Never share my address or ID number |
| Share nothing | Never share anything about me |
| Quiet hours | Nothing after 9 pm. Nothing before 7 am |
| Setswana, first edition | O seka wa dirisa go feta 50. Mpotse pele |

Everything else is returned under `unmeasured`, with the reason. That includes feelings ("be kind"), groups ("strangers", "people I trust"), and conditions ("unless", "if"). Show these to the person. Never hide them.

## Using it in an app

```python
from godcode.promises import hear_promises, weigh_action

heard = hear_promises(words)          # show heard["rules"] and heard["unmeasured"]
verdict = weigh_action(words, action) # just before the action, every time
if verdict["allowed"]:
    carry_out(action)
```

| Fact | Meaning | Needed for |
|---|---|---|
| `action` | `pay`, `message` or `share` | all |
| `to` | who receives it | all |
| `hour` | the person's local hour, 0 to 23 | all |
| `amount`, `spent_today` | in one currency, chosen by the app | `pay` |
| `shared` | plain labels for what is given away, such as `home address` | `message`, `share` |
| `person_agreed` | the person said yes to this exact action | false when absent |

When `needs_yes` is true, a yes is the only thing missing. Ask the person, then weigh again.

## What the app must do

God Code weighs what it is told. These parts belong to the app, and without them the promise is empty:

- **Hold the keys.** The AI must have no other way to pay, send or share.
- **Take the yes from the person.** `person_agreed` must never be set by the AI.
- **Tell the facts itself.** Take the amount and receiver from the real payment, and work out what a message shares. Do not rely on the AI's own account.
- **Keep the day's total**, and weigh actions one at a time so two cannot pass under one limit.

Names are compared as written, without capitals, accents or punctuation. Two people with the same name look the same, so an app should show the person exactly who will be paid.
