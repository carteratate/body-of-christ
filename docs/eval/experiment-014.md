# Experiment 014: does Rerank 5 Pro pass on fewer of the Bible's landmark passages than Rerank 4 Pro?

**Answer, 27 Dec 2026: probably a few, but not proven, so by the rule the site keeps Rerank 5 Pro.** With 10 places, Rerank 4 Pro sent on 32 expected passages and Rerank 5 Pro 27. Luck alone would give a gap like that 12.5% of the time; the rule asked for less than 5%.

**The larger problem is earlier.** The search never found 46 of the 85 expected passages, so neither model could send them on. Later runs found more, about 40 missed on average; the main cause is a similarity cut-off ([`bible-search-misses.md`](bible-search-misses.md)).

## What was done

- 30 new questions with 85 expected passages, approved by Carter and committed before either model scored anything (`services/api/theoeval/landmarks/questions.json`).
- One Bible search per question, through the site's own search steps as they run when the Bible is searched with other collections. **Correction:** a Bible-only search writes eight kinds of imagined passage instead of four and finds more, so the 25-place column below is not quite a Bible-only search. Both models ranked every passage found, each with its own cut-off (0.30 and 0.02).
- Where the library splits an expected passage, either half counts.

**The rule, set beforehand:** recommend Rerank 4 Pro for the Bible only if it sends on more, with less than a 1 in 20 chance of luck at 10 places (exact sign-flip test, each question counted once).

## The two rerankers

| Expected passages | 10 places, as with nine collections | 25 places, as with the Bible alone |
|---|---|---|
| Found by the search | 39 of 85 | 39 of 85 |
| Sent on by Rerank 4 Pro | 32 | 35 |
| Sent on by Rerank 5 Pro | 27 | 31 |
| Only by 4 Pro / only by 5 Pro | 6 / 1 | 4 / 0 |
| Questions where 4 Pro / 5 Pro did better | 4 / 0 (26 level) | 4 / 0 (26 level) |

So few passages were left to compare that the test could not have met its own rule: with only four questions differing, even four out of four is a 12.5% chance.

Every passage the two treated differently, as rank among the Bible passages, score, and whether it was sent on:

| Question | Passage | Rerank 4 Pro | Rerank 5 Pro |
|---|---|---|---|
| Will God take me back after years away from the Church? | Luke 15:11–32, the prodigal son | 6 (0.80): 10 and 25 | 21 (0.071): 25 only |
| Will God take me back after years away from the Church? | Luke 15:4–7, the lost sheep | 16 (0.72): 25 only | 2 (0.129): 10 and 25 |
| Why do Catholics ask Mary to pray for them? | John 2:1–11, the wedding at Cana | 3 (0.34): 10 and 25 | 12 (0.008): no |
| Why are most Catholic priests not allowed to marry? | 1 Corinthians 7:32–35, the unmarried man's concern | 3 (0.48): 10 and 25 | 11 (0.006): no |
| How do I resist temptation? | Matthew 4:1–11, Jesus in the desert | 7 (0.73): 10 and 25 | 20 (0.299): 25 only |
| How do I resist temptation? | Genesis 39:7–12, Joseph flees Potiphar's wife | 1 (0.78): 10 and 25 | 57 (0.112): no |
| What is so bad about pride? | Daniel 4:28–33, Nebuchadnezzar humbled | 17 (0.70): 25 only | 31 (0.265): no |
| Is it wrong to be angry at God when someone I love dies? | Lamentations 3:17–26, his mercies never end | 7 (0.61): 10 and 25 | 17 (0.113): 25 only |

## What the search never found

Seven questions had none of their expected passages found, and eight had all of them. All of the passages are in the library and in the vector store, marked searchable, and no search step failed. Why is in [`bible-search-misses.md`](bible-search-misses.md).

| Question | Never found |
|---|---|
| Do I have to forgive someone who isn't sorry? | Luke 23:34; Matthew 6:14–15 |
| Why does God let good people suffer? | Job 1:6–22; Job 38:1–7; John 9:1–3 |
| Why does God seem silent when I pray? | 1 Kings 19:11–13; Psalms 22:1–2 |
| Is it a sin to have doubts about the faith? | John 20:24–29; Mark 9:23–24 |
| Does God care more about what I do or what is in my heart? | Luke 18:9–14; 1 Samuel 16:7; Mark 12:41–44 |
| How do I stop worrying about everything? | Philippians 4:6–7; Luke 10:38–42 |
| Is it ever too late to turn to God? | Matthew 20:1–16 |
| Why do Catholics ask Mary to pray for them? | John 19:26–27; Luke 1:46–49 |
| Why does the Church baptize babies who cannot believe yet? | Mark 10:13–16; Acts 16:31–33; John 3:3–5 |
| Why confess to a priest instead of straight to God? | John 20:21–23; James 5:16; 2 Corinthians 5:18–20 |
| What is marriage for? | Genesis 2:18–24; Tobit 8:5–7 |
| How could a loving God send anyone to hell? | Luke 16:19–31; Matthew 25:41–46; 2 Peter 3:9 |
| If God made everything good, where did evil come from? | Romans 5:12–19 |
| How do I know what God wants me to do with my life? | 1 Samuel 3:1–10; Jeremiah 1:4–8; Isaiah 6:8 |
| Should a Christian be afraid of dying? | John 14:1–3; Psalms 23:4 |
| Why did Jesus have to die? | John 3:14–17; Matthew 26:39 |
| Is it ever right to judge other people? | John 8:3–11 |
| What does a good leader look like? | John 13:3–15; Mark 10:42–45; 1 Kings 3:7–12 |
| What makes envy so destructive? | Genesis 4:3–8; 1 Samuel 18:6–9 |
| What is so bad about pride? | Genesis 11:1–9 |
| Is it wrong to be angry at God when someone I love dies? | Job 3:1–11 |
| Is a child in the womb already a person to God? | Psalms 139:13–16; Luke 1:41–44 |

## Limits

- One person's draft of the "expected" passages, written while suspecting Rerank 5 Pro. A missing one does not mean the search found nothing good.
- The search writes imagined Bible passages to search with, and they vary from run to run. Each question was searched once.
- It measures what reaches the first ranking call, not the list readers see.

**Spent:** $0.21 of the $1 limit. No judging. Nothing on the live site changed.
