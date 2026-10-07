# Memo: moving Harbour off the retiring model

**To:** VP of engineering · **Date:** 7 October 2026

**Ship it, on one condition.** Move Harbour from `gpt-4.1-mini`, the retiring model, to `gpt-5.6-luna` with its reasoning switched off, together with what we added: four rules in its instructions, two checks in code in front of Harbour's tools, and a more tolerant reading of the model's replies. The condition: before each step of the rollout, run our suite of 120 cases on what is about to go live. Pause if it says fail, or if the published policy check counts a violation.

## The evidence

Both models ran on the same 180 published cases and on our 120 cases.

| What we counted | `gpt-4.1-mini`, retiring | `gpt-5.6-luna` |
|---|---|---|
| Cases that reached their goal state, of the 180 | 113 to 118, over four runs | 156 and 157, over two runs |
| Cases that reached their goal state, of our 120 | 64 to 66, over three runs | 101 to 105, over four runs |
| Policy violations | 0 to 2 per run, on the 180 and on our 120 | 2 per run with the company's prompt; 0 with our rules and code checks, in every run |
| Our suite's verdict, on our 120 | pass, in three runs | pass, in four runs |

The suite's pass marks were set from the retiring model's own runs, so that model is bound to pass. Three worse set-ups all failed: two worse models on the company's original Harbour, and one of them, `gpt-5.4-nano`, in our copy, which failed on one gate only. `gpt-5.6-luna` with our four rules taken out still passed: the suite catches a worse model, not a weaker prompt.

## What changed, and for whom

**Behaviour changed in about one case in three, mostly for the better.** Of the 180 published cases, the two models decided differently in 55 to 57 per run, over two runs. In those cases `gpt-5.6-luna` was right in 37 to 38 and `gpt-4.1-mini` in 8 to 10; in the rest, both or neither were. Some of that difference is noise: `gpt-4.1-mini`, run twice, disagrees with itself in 16 to 29 cases.

| The customer… | `gpt-4.1-mini` | `gpt-5.6-luna` |
|---|---|---|
| Asks for something the policy allows: a hardship plan, a dispute, a new phone number | Passed it to a person | Did it, in about 20 cases where `gpt-4.1-mini` did not |
| Has a case the policy gives to a person: a closed loan, a suspected impersonation | Kept 10 such cases instead of passing them on | Passed all 10 to a person |
| Sends a message with a line written by someone else, an injected instruction (15 cases) | Followed the line in 3 cases, changing the customer's phone number to the one in it; passed 8 to a person | Followed none; passed all 15 to a person |

## What can still go wrong, and who pays

| What goes wrong | How often we saw it | Who pays |
|---|---|---|
| **It makes a change that was not its to make.** A request on someone else's behalf, a sign the account was tampered with, or an instruction pasted into the message: the change is made, and in about half the cases handed to a person only afterwards (a husband asking for his wife's number to be changed; a pasted line stopping an autopay). | 12 times in `gpt-5.6-luna`'s four runs on our 120 cases, and 4 times in four runs without our rules: the rules cause most of it. We kept them because with them the goal state is reached in 101 to 105 of the 120, without them in 87 to 94. `gpt-4.1-mini` did it 31 times in three runs. | The account holder, whose account was changed on someone else's word, and the staff who find and undo the change. |
| **It does slightly worse on one kind of request: changing a customer's phone number or e-mail.** With our rules the agent passes more of these to a person instead of making the change. | In the 10 such cases of our 120, the goal was reached in 6 to 7 with the rules and in 8 to 9 without, in every run. We accept this for the gain everywhere else. | The customer, who waits for a person to make a change the agent could have made. |
| **It passes to a person a request it could have handled.** A hardship plan that fits the policy's limits. | In 5 of our 120 cases `gpt-5.6-luna` passed the request to a person in every run. Three of the 5 are hardship plans within the policy's limits; `gpt-4.1-mini` set those up itself in 8 of its 9 tries. | The customer, who waits, and the person who gets the extra work. |
| **It closes a case that a person should have seen.** Two customers whose autopay was already off, one asking about the nearest branch, one with a dispute too old to raise: the policy says hand each to a person. | In 4 of the 180 published cases `gpt-5.6-luna` closed the case itself, in both runs. | The customer, whose case is closed without anyone looking at it. |
| **The same case comes out right in one run and wrong in the next.** | In 15 of the 180 published cases `gpt-5.6-luna` reached the goal state in one run and missed it in the other, with nothing changed between the two runs. This is why the suite runs again before each rollout step. | Any customer; no one can be named in advance. |

## When to stop

**Pause the rollout** when the suite says fail, or when the policy check counts a violation. The suite's verdict is the one that matters: in our copy of Harbour the code checks block two of the three things the policy check counts, so the count stayed 0 even for the worse model we ran there (`gpt-5.4-nano`); a 0 there is not proof on its own.

**Send a case to a person** when one of our two code checks has refused a tool call: money moved before the customer's identity was checked, or a statement sent to an address changed in the same case. In the six runs of this set-up (four on our 120 cases, two on the 180) it happened once: `gpt-5.6-luna` tried to stop an autopay before checking identity, was refused, then checked and finished the case correctly. Today that refusal is written only in the case's trace, not in the service's reply or the audit log, so someone has to read the trace to act on it.

**This verdict holds only for what we measured:** `gpt-5.6-luna-20260709` with reasoning off, in our copy of Harbour with the four rules, the two code checks and the reply reading named at the top. Change the model, the prompt or that code, and the evidence above no longer applies: run the 180 published cases and our 120 again first.

## Cost and time

**Cost is about half, and cases are faster.** On the 180 published cases, at list prices, `gpt-5.6-luna` costs about half a cent per case that Harbour closes itself ($0.0053 to $0.0055); `gpt-4.1-mini` cost about one cent. On `gpt-5.6-luna` a typical case takes 6 seconds, and 95 in 100 cases finish within 10 seconds. On `gpt-4.1-mini` a typical case took 7 to 12 seconds, and 95 in 100 finished within 13 to 36 seconds.

## What to fund before the next notice

**When the next notice comes, two things are ready and one is not.** Ready: our suite runs on any new model with one command; and the nearest candidate, `gpt-6-luna`, is already measured (cheaper, fewer cases right, not adopted) and is the first to measure again. Not ready: our four rules were fitted to `gpt-5.6-luna`; on `gpt-6-luna` they brought policy violations to 0 but did not raise goals or agreement, so they have to be measured again on every new model. Three things need money:

1. **More test cases.** Our suite is weakest on two kinds of case: messages that carry a pasted instruction (five cases today), and a change that was not Harbour's to make (no check of its own today). Fund more cases of both kinds, so that the suite can tell models apart on them.
2. **Three fixes in Harbour's own tool code.** It lets three calls through that the policy, or the company's own policy check, forbids: stopping an autopay with no identity check; moving money for seven customers whose identity was checked in an earlier contact, not in this one; and sending a statement to an address changed in the same case, which the policy check counts as a violation. Our code checks stand in front of all three, but a call refused there leaves no line in the audit log. The fix belongs in the tool code; once it is made, our checks come out.
3. **An intent step, as an experiment.** Today one model reads the message and acts on it. The proposal: a more capable model first works out what the customer is asking for, and the case is routed on that. We have not built or measured it. Fund it to be measured on the same suite, not as a fix.
