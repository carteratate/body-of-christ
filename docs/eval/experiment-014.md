# Experiment 014: does Rerank 5 Pro pass on fewer of the Bible's landmark passages than Rerank 4 Pro?

**Status, 27 Dec 2026: the plan. Nothing has been bought yet.** Carter approved the questions, the expected passages and the rule.

- **30 new questions, 85 expected passages** (`services/api/theoeval/landmarks/questions.json`), written before either model scored anything.
- One Bible search per question, through the site's own steps. Both models rank every passage it finds, each with its own cut-off (0.30 and 0.02).
- **Counted:** expected passages each model sends on, with 10 places (as in a nine-collection search). Also reported with 25 (a Bible-only search).
- Where the library splits an expected passage, either half counts. Passages the search never finds are listed separately.

**The rule:** recommend Rerank 4 Pro for the Bible only if it sends on more, with less than a 1 in 20 chance of luck at 10 places (exact sign-flip test, each question counted once). Otherwise keep Rerank 5 Pro.

Limit: $1. Nothing on the live site changes.
