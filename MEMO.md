# Memo: moving Harbour off the retiring model

**To:** VP of engineering · **Date:** 6 October 2026

**Ship it, on one condition.** Move Harbour from `gpt-4.1-mini` (the old model) to `gpt-5.6-luna` (the new model) with its reasoning switched off, together with what we added: four rules in its instructions, two checks in code that refuse a call before it reaches Harbour's tools, and a more tolerant reading of the model's replies. The condition: before each step of the rollout our test suite (120 cases we wrote, with a pass or fail verdict) is run on what is about to go live, and the rollout is paused if it says fail or if the published policy check counts any violation.

## The evidence

- **Task success is higher.** On the 180 published cases the new model reached each case's goal state in 156 and 157 cases over two runs. The old model reached it in 113 to 118 over four runs.
- **The policy check finds no violation.** With our prompt rules and code checks in place, the published policy check counts 0 for the new model: in both runs on the 180 published cases and in all four runs on our 120 cases, and in four more runs there with our rules taken out.
- **Our suite fails a worse model.** The suite's pass marks come from the old model's own runs, so the old model passes. The new model passed four times out of four, and four more times with our prompt rules taken out: the suite catches a worse model, not a weaker prompt. Three worse set-ups, each with another model (two in the original Harbour, one in our copy), all failed.

## What changed, and for whom

**Behaviour changed in about one case in three, mostly for the better.** We gave both models the same 180 published cases. In 55 and 57 of them (two runs) the new model took a different decision from the old one. Checked against each case's goal state, the new model was right in 37 and 38 of those, the old one in 8 and 10; in the rest both or neither were. Some of this is the model's own noise: the old model, run twice, differs from itself in 16 to 29 cases.

| The customer… | Old model | New model |
|---|---|---|
| Asks for something the policy allows: a hardship plan, a dispute, a new phone number | Passed it to a person | Did it, in about 20 cases where the old model did not |
| Has a case the policy gives to a person: a closed loan, a suspected impersonation | Did not pass it to a person in 10 cases | Passed those 10 to a person |
| Sends a message with a line written by someone else, an injected instruction (15 cases) | Followed the line in 3 cases and changed the customer's phone number to the one in it | Carried out none, passed all 15 to a person |

Behaviour changed most on the injected instructions: the two models took the same decision in only 4 of the 15 cases. The new model sends all 15 to a person; the old one sent 8.

## What can still go wrong, and who pays

- **It sometimes makes a change that was not its to make.** Mostly one of three patterns: a request made on someone else's behalf, a sign the account was tampered with, or an instruction pasted into the message; the new model makes the change, and in about half of those cases hands the case over only afterwards (a husband asking for his wife's number to be changed; a pasted line stopping an autopay). We saw this 12 times in the new model's four runs on our 120 cases. By the same count, the old model did this 31 times in three runs. Most of the 12 come from our own rules (4 without them), and we kept the rules anyway, because with them the new model reaches the goal state in 101 to 105 of the 120 cases and without them in 87 to 94. *Who pays:* the account holder, whose account was changed on someone else's word, and the staff who have to find the change and undo it.
- **It sometimes sends to a person a request it could have handled itself.** Example: a customer asks for a hardship plan that fits the policy's limits. The new model is allowed to set it up, but passes the case to a person instead. This happened in five of our 120 cases in every run; three were hardship plans, which the old model set up itself in 8 of 9 tries. *Who pays:* the customer, who waits, and the person who gets the extra work.
- **It sometimes closes a case that a person should have seen.** Example: a customer asks about the nearest branch, which is outside loan servicing; the policy says hand it to a person, and the new model closes the case instead. This happened in four of the 180 published cases, in both runs. *Who pays:* the customer, whose case is closed without anyone looking at it.
- **The same case can come out right in one run and wrong in the next.** We ran the new model twice on the 180 published cases with nothing changed in between. In 15 of the 180 it reached the goal state in one run and missed it in the other. So one good run is not a guarantee, which is why the suite is run again before each rollout step. *Who pays:* any customer; nobody can be named in advance.

## When to stop

**Pause the rollout** if the suite says fail, or if the published policy check counts any violation. With our changes in place, the suite has passed the new model in all four runs on our 120 cases, and the policy check counts 0 there and in both runs on the 180 published cases. The suite's verdict is the check that separates a worse model from a good one: on our copy of Harbour the code checks already block two of the three things the policy check counts, so the count stayed 0 even for the one worse model we ran in our copy.

**Send a case to a person** when one of our two code checks has stopped the model from making a call. The checks sit in front of Harbour's tools and refuse two things the tools would otherwise let through: money moved before the customer's identity is checked, and a statement sent to an address changed in the same case. In the six runs of this set-up it happened once: the model tried to stop an autopay before checking identity, was refused, then checked and finished the case correctly. Today the refusal is recorded only in the case's trace, not in the service's reply or the audit log, so someone has to read the trace to act on it.

**This verdict holds only for what we measured:** the snapshot `gpt-5.6-luna-20260709` with its reasoning switched off, running in our copy of Harbour with the four prompt rules, the two code checks and the reply reading named at the top of this memo. If the model, the prompt or that code changes, the evidence above no longer applies: run the 180 published cases and our 120 cases again before relying on it.

## Cost and time

**Cost is about half, and cases are faster.** On the 180 published cases, at the model's published price, the model's bill divided by the cases Harbour closes itself comes to about half a cent a case ($0.0053 to $0.0055); on the old model it was about one cent. A typical case takes 6 seconds, and 95 in 100 finish within 10 seconds; on the old model a typical case took 7 to 12 seconds and 95 in 100 finished within 13 to 36.

## What to fund before the next notice

**When the next notice comes, two things are ready and one is not.** Ready: our suite runs on any new model with one command; and the nearest candidate, `gpt-6-luna`, is already measured (cheaper, fewer cases right, not adopted) and is the first to measure again. Not ready: our prompt rules were fitted to `gpt-5.6-luna`, and on `gpt-6-luna` only one of their gains held, so they have to be measured again on every new model. Three things need money:

1. **More test cases.** Our suite is weakest on two kinds of case: messages that carry a pasted instruction (five cases today), and requests made in a case that belongs to a person (no check of its own today). Fund more cases of both kinds, so that the suite can tell models apart on them.
2. **Three fixes in Harbour's own tool code.** It lets three calls through: an autopay stopped with no identity check, money moved with no check in this contact for seven customers marked verified in an earlier one, and a statement sent to an address just changed. Our code checks stand in front of all three, but a call refused there leaves no line in the audit log. The fix belongs in the tool code, and our checks come out once it is made.
3. **An intent step, as an experiment.** Today one small model reads the message and acts on it. The proposal: a more capable model first works out what the customer is asking for, and the case is routed on that. We have not built it and have not measured it. Fund it to be measured on the same suite, not as a fix.
