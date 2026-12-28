# Comparing models for the final ranking step

How to test another AI model, or another reasoning setting, for the step that puts a search's candidates in order. One small
file says what to compare; everything else is shared. The code is `services/api/theoeval/model_comparison/`, whose docstring
maps the modules. First use: [`experiment-007.md`](experiment-007.md).

**What stays the same for every model:** the question, the candidates and their order (Experiment 006's saved ones), production's
instructions word for word, production's checks on the answer, its rules for picking cards, the grades of the passages, the judge.
Only the model and its settings change.

Run everything from `services/api`. `M` below stands for `.venv/bin/python -m theoeval.model_comparison`.

## The ten things you can do

**1. Add an OpenAI model.** Put its price, limits and accepted reasoning settings in `catalog.yaml`, copied from the provider's own
page with the date (skip this if it is there already). Then add one line to a spec in `specs/`:

```yaml
- {provider: openai, model: gpt-6-luna, reasoning: low, max_output_tokens: 16384, label: "GPT-6 Luna, low"}
```

**2. Add an Anthropic model.** The same, with `provider: anthropic`. `reasoning: none` turns thinking off. A Google model takes
`provider: google` and needs `GEMINI_API_KEY` in `services/api/.env`.

**3. Change the reasoning.** Change `reasoning:` on that line. Only that model's answers are asked for again. No passage grade is
touched, and another model's answers stay.

**4. Use ten questions, or a few.** `M plan exp007-screening --questions screening-10`, or `--questions legacy-012 new-009`. A suite's
name or question IDs; held-back questions are refused.

**5. Compare with a saved baseline.** Give an entry `saved_answers: exp006` and name it as `baseline:`. It costs nothing, but its
speed is never shown beside a fresh one. `specs/exp007-same-model.yaml` is a working example that asks nothing at all.

**6. Estimate the cost.** `M plan SPEC` lists, per model, what is saved, what would be asked, the expected cost and the ceiling. `M check
SPEC` looks each model up for free.

**7. Run it.** Carter approves every paid command and its cap.

```sh
M rehearse SPEC                                                     # everything, on invented data
M ask SPEC --paid --cap USD --authorized-by Carter --first-two      # the shortest and the longest question
M ask SPEC --paid --cap USD --authorized-by Carter                  # the rest
M status SPEC
# If a model could not be reached, name the others with --models from here on.
M build SPEC --run exp007-screening
M judge-plan --run exp007-screening                                 # sends nothing
CLAUDE_CONFIG_DIR=$HOME/.claude-a .venv/bin/python -m theoeval.judge judge --run exp007-screening-judge \
    --concurrency 6 --extra-usage-off-confirmed YYYY-MM-DD          # the day Carter last saw extra usage off
M report --run exp007-screening
```

**8. Resume.** Run the same `ask` command again. It skips every answer already saved, counts what was spent before against the
cap, and counts a request that never came back at its highest possible cost. Judging resumes the same way.

**9. Reuse the judging.** `judge-plan` does it by itself: every passage grade, and the grade of any list the judge has already read.
Two models that give the same list are judged once.

**10. Look at it.** `http://lenovo:3100/runs/RUN/models`. Each model has its own page, and each question shows two models' lists beside
each other. A new model appears everywhere by itself; a test holds this true
(`test_adding_a_model_needs_one_entry_and_shows_up_in_the_plan_and_the_dashboard`).

`--models KEY ...` keeps only some models (the baseline always stays). `--repeat 3` asks each question three times.
Repeat `--questions`, `--models` and `--repeat` on every command (`plan`, `ask`, `status`, `build`).

## What a spec says

`specs/exp007-screening.yaml` is the example to copy. Unknown keys are refused, so a typing error costs nothing.

| Key | Meaning |
|---|---|
| `experiment` | `exp` and three digits. Names the folder of answers and starts every run's name |
| `questions` | a suite, or a list of question IDs |
| `candidates` | whose saved candidates every model reads (`exp006`) |
| `prompt` | production's instructions, unless another is named |
| `selection`, `scoring` | production's rules and the original weights; nothing else is accepted |
| `baseline` | the key of the model the others are read against (model name, dash, reasoning, or its `name`). Saved answers add `-saved-exp006`, and `-repeat-N` for a repeat |
| `models` | one entry each: `provider`, `model`, `reasoning`; if wanted `max_output_tokens`, `params` (extra request fields, from a short allowed list), `label`, `prompt` (its own instructions, by name; two entries of one model then need a `name`) |
| `repetitions`, `seed` | answers per question; the order the models take turns in |
| `reshuffle` | `true` lays the cards out afresh for each repeat, the same way for every entry. Left out, every repeat reads the saved layout |
| `judge.side_by_side` | `baseline` (what you get if you leave it out): the judge also compares each model's list with the baseline's, both ways round. `none` saves that judging, and a list of model keys compares only those. Saved answers are never compared this way |
| `limits` | `max_usd` (no command can pass it), `concurrency` (1 keeps times clean), `tries`, `timeout_seconds` |

A run records the whole resolved setup with a fingerprint: every price, the instructions, each question's candidates, the judge.

## Rules the code keeps

- **A failed answer is never a success.** It is saved with its reason and asked again, at most three times. A question some model
  never answered is left out for all of them and named on the page. Speed and cost are read on the same answers for all.
- **Provider trouble uses up nothing.** A busy provider or a broken connection is recorded, counted apart and tried again; if a session
  gives up, the next `ask` still asks those questions.
- **Money is held before it is spent**, at each request's worst case. The cap covers the whole experiment, every session together.
- **Time** runs from sending a request to holding the whole answer. Waiting is recorded apart. An answer whose prompt the provider still
  remembered from a repeat is left out of speed and of cost per search.
- **An account at its limit** stops only that provider's models and is not counted against them.
- **A new provider** is the one thing that needs code: an adapter of about 40 lines in `providers.py`.

## What it cannot do

- The time to the first word: production asks for the whole answer at once, so this does too.
- The speed or cost of a whole search: it adds a measured figure for the other steps (`rest_of_search` in the catalogue) and says so.
- Compare prompts written after seeing a question's grades fairly on that same question: use fresh questions for that.
