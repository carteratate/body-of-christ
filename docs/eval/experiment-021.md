# Experiment 021: does the final model choose better if it thinks first?

**Status, 31 Dec 2026: running.** Approved by Carter. The live site does not change.

GPT-6.1 Terra reads about 30 passages and picks the reader's list. It runs at "low" reasoning, and its answers are typically 46 tokens long, barely more than the list itself: it picks almost without thinking. "Medium" was never tested.

**One change:** Terra runs at medium. It gets the same request as in today's saved searches: same passages, same order, same instructions.

- **Questions:** the 45 of Experiment 020.
- **Judging:** the blind judge compares each new list with today's saved one, both ways round. Every passage either list shows is graded.
- **Rule, fixed before buying** (the one used since Experiment 017): recommend it if, over the 45 questions, the judge prefers its lists with less than a 1 in 10 chance of luck, and the 95% range of the difference in passage points is not wholly below zero.
- **Waiting time** is reported beside the result and is Carter's to weigh. The site gives up on Terra after 20 seconds and uses its own rule. Here Terra gets 60, and answers slower than 20 are counted.
- **Limits:** $3 at OpenAI, 3.5 million Claude subscription tokens.
