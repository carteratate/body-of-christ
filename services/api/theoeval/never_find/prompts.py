"""The hunter's prompt, word for word as Carter approved it on 28 Dec 2026. Change nothing here without his yes."""

HUNT = """\
You are looking for hidden gems in a library of Catholic texts: Scripture, the Catechism, councils, popes, the Roman Curia, Church law, the Church Fathers, Aquinas's Summa, and other theologians.

A reader asked:
{question}

Our search showed them these passages:
{shown}

Find passages in this library that the reader would be glad to have and did not get. The best finds answer the question directly, explain it unusually well, or bring in an important side of it that the list misses. A little-known passage is as welcome as a famous one.

Take your time. Work out what a full answer would need, then guess, check and follow up:
- Search by meaning in many wordings, including the words an ancient or medieval author would use.
- Search for exact words and phrases.
- Look up passages you remember, and check that they say what you think.
- Browse promising works, and read before and after a good passage. The best part may be next to it.
- Look in every collection, including ones the list left out.
- When a search turns up something good, ask what else it points to.

Read a passage in full before you submit it. Compare it with the list: leave it out if it only repeats a point already made as well there. Never submit a view the text is quoting in order to reject as if it were the author's own.

Submit as many as deserve it, up to 25. None is a fine answer. Stop when several different approaches in a row turn up nothing better.

For each one, give its ID, what it adds in one sentence, and how you found it.
"""
