# Gap audit: the evaluation platform against its plan (#686)

Audited 20 Dec 2026 (US time) against `origin/master` 715fba63 (after #768). Every capability the plan
asks for has one status:

- **implemented**: the code is on master, but no test exercises it (or the row is a rule
  that needs no code);
- **offline-tested**: the code is on master and a named test runs it on fakes or fixtures,
  with no live call. When part of the capability is still to build (usually the dashboard page
  that shows it), "What's missing" says so;
- **real-provider-tested**: it has run against a real provider or the real Claude
  subscription. **No row qualifies.** `docs/eval/review-guide.md:7` and `:300` say nothing
  of the new platform has run for real, `docs/eval/trials.md` holds instructions and no
  results, and no merged PR body reports a real run. (The old runner and its API-key judge
  did run for real before this plan: `docs/eval/ROUND3_REPORT.md`.)
- **outstanding**: not built, or built only in a form that doesn't meet the plan (for example, the code exists but gives a wrong or misleading answer). The row says what is missing. A capability whose core is built and tested but whose page or a later part is still to come is offline-tested, with that part named.

Test names are in `services/api/tests/`. "judge.py" means `test_theoeval_judge.py`, and so on
for the other `test_theoeval_*` files. Carter's 20 Dec decisions are "Carter item N"
(`~/overnight/lanes/carter-review-20dec.md`). Codes such as G11 or J7 are entries in the
earlier gap list (`~/overnight/lanes/eval-gaps.md`); eval1, eval2b and eval2c are the agent
lanes building the platform.

**Still open, not counted as done:** #769, a first-time-reader wording pass over the
dashboard before Trial 1; no status depends on it. Every other eval-platform PR from Carter's
20 Dec items 1–5 and the gap list has merged (#752, #754, #755, #758, #759, #761, #766, and
#768, which makes `judge measure` name the account the preflight checked).

**Tests run for this audit:** every `test_theoeval_*` file this audit cites, plus the old
runner's guard tests, on master: all passed. The dashboard's own (vitest) tests were not
run here; CI runs them.

## Summary

| Status | Rows |
|---|---:|
| implemented | 16 |
| offline-tested | 221 |
| real-provider-tested | 0 |
| outstanding | 29 |
| **Total** | 266 |

---

## Start here and Boundaries

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| First deliverable: two configurations, one fixed question, complete fixture passages, recorded stage decisions, synthetic judgments | offline-tested | `theoeval/fixtures/prayer/`; slice.py `test_both_arms_complete_through_the_contracts_with_fake_billing_only`, contracts.py `test_every_fixture_grade_is_marked_synthetic_and_every_text_matches_its_hash` (#696, #698) | |
| Click a lost passage to see the stage that removed it | offline-tested | contracts.py `test_a_lost_passage_names_the_stage_that_removed_it`, slice.py `test_the_losses_the_api_reports_are_the_fixtures_losses`; `components/LostPassages.tsx` (#698) | |
| Change the scoring profile locally; both scores recompute with no model call | offline-tested | slice.py `test_exploring_a_profile_recomputes_both_arms_and_writes_nothing` (#698) | |
| Offline, no network, zero spend by default | offline-tested | offline.py `test_every_offline_command_runs_without_the_network`, `test_live_work_is_refused_not_attempted` (#706) | |
| Never source or export an env file | implemented | judge env allowlist: judge.py `test_env_allowlist_drops_billing_variables` covers the judge only | A rule for operators: never source `.env` into the shell; the code reads it itself |
| No production writes, migrations, deployments or search-default changes | offline-tested | offline.py `test_no_theoeval_module_imports_a_provider_or_database_client`; tracing.py `test_traced_and_untraced_runs_match_master_golden` | |
| No automatic model promotion or public Fastlane switch | implemented | Fastlane arms live only in `registry.fastlane_arm`; tracing.py `test_production_still_refuses_a_pipeline_without_cohere` | No promotion code exists, by design |
| User search histories kept out of fixtures and logs | implemented | fixtures are hand-written (`fixtures/prayer/spec.json`) | No test checks it |
| Real retrieval needs an approved budget before live calls | offline-tested | live.py `test_a_paid_run_refuses_without_a_cap_and_an_authorizer`, contracts.py `test_a_paid_run_needs_an_authorized_cap_and_reserves_the_worst_case_first` (#712) | |
| Judging only on the subscription; never an API key, overage, credits or another provider | offline-tested | judge.py `test_preflight_refuses_non_subscription_auth`, contracts.py `test_a_subscription_run_never_reaches_a_paid_provider` (#702) | Real confirmation is Trial 1 (Carter item 1) |
| Pause when eligibility or billing can't be established | offline-tested | judge.py `test_queue_refuses_without_preflight_and_leaves_jobs_exportable` | |
| No human labelling, hosted service, dashboard launcher, Google judge, graph or Deep Research in v1 | implemented | slice.py `test_the_api_reads_only_runs_and_only_by_get` covers the launcher | Exclusions; nothing to build |
| Agents and operators run experiments through the CLI | offline-tested | `python -m theoeval`; offline.py `test_every_offline_command_runs_without_the_network` | |
| Current runner and historical reports stay usable | offline-tested | eval_suite_guards.py (5 tests), analyze_eval.py `test_total_recomputes_from_dimensions_under_current_weights` | |

## Existing systems to extend

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Migrate the 80 questions with text, index, category and rationale unchanged | offline-tested | suites.py `test_the_80_legacy_questions_migrate_exactly` (#699) | |
| Keep the legacy runner's attempts, resume guards, pricing and reports | offline-tested | eval_suite_guards.py `test_fatal_errors_abort_the_suite`, `test_experiment_fingerprint_records_pricing_schedule`; analyze_eval.py | |
| Replace the hard-coded five collections with the resolved live defaults | offline-tested | `scripts/run_eval_suite.py:56-68`; suites.py `test_the_runner_defaults_to_the_fresh_visitor_search` | |
| Keep shared captures, independent HyDE draws and randomized order (`compare/`) | offline-tested | shared_eval_runner.py `test_capture_runs_shared_remote_steps_once_and_derives_pipeline_depths`, `test_capture_does_not_share_one_pool_across_differing_rrf_k` | |
| Replace 300-character judge inputs, pipeline names and reranker scores | outstanding | A new judge replaces it (`theoeval/judge/`, offline-tested below). The legacy `app/rag/compare/judge.py:280,296,298` still sends pipeline names, `score=` and `content[:300]` | Carter's call: retire the legacy judge or label it "historical only" (old C6) |
| Verify actual judge payloads, including overlap metadata | offline-tested | judge.py `test_no_evaluation_only_field_reaches_a_judge`, `test_prompts_carry_no_identity_score_or_rank` | Covers the new judge only |
| Trace stage boundaries, focused budgets, source caps, reranker choice, fallback | offline-tested | tracing.py `test_healthy_run_traces_each_stage_in_order`, `test_a_cohere_failure_keeps_rrf_order_and_says_so`, `test_seat_trim_names_the_keep_floor` (#701) | |
| A terminal fusion-only route and an LLM-only route, with tests | offline-tested | tracing.py `test_fusion_only_returns_rrf_order_unscored`, `test_listwise_only_seats_each_collection_in_rrf_order`, `test_listwise_only_failure_keeps_rrf_order_as_results` | |
| Extract the republish checks' work/anchor, role, voice and range matchers | offline-tested | `theoeval/matchers.py`; matchers.py `test_a_matcher_reads_the_evaluations_passage_records`, `test_ranking_assertions_say_where` (#741). Corpus integrity (the republish checks) stays apart from ranking quality (the evaluation's assertions), `matchers.py:1-9` | |
| Keep the existing republish checks | offline-tested | `tests/test_republish_checks.py` still on master (#741) | |
| Extend the legacy tests (`eval_suite_guards`, `shared_eval_runner`, `analyze_eval`) | offline-tested | all three files on master, passing | |
| Old reports are historical context only | implemented | `docs/eval/ROUND3_REPORT.md` and the others untouched; no code compares old totals | |
| Known retrieval failures carried forward as fixtures | offline-tested | `suites/diagnostics.jsonl` (9 `known-failure` cases), suites.py `test_known_failures_are_diagnostics_naming_their_source` (#744) | `docs/2026-10-12-dual-lane-retrieval-plan.md` is not on master |

## Delivery sequence: steps and exit tests

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| 0. Versioned schemas, fakes, artifact layout, spending policy, two-arm fixture; no credentials | offline-tested | contracts.py `test_a_record_from_another_schema_version_is_refused`, `test_every_fake_serves_the_fixture_offline_and_records_a_span`, `test_the_fixture_needs_no_repo_outside_services_api` (#696) | |
| 1. Vertical slice reproduces the first deliverable from a clean checkout | offline-tested | slice.py `test_the_run_reproduces_the_committed_fixture_trace` (#698) | |
| 2A. 80 migrated exactly, 20 new, named subsets, deterministic dry-run plans | offline-tested | suites.py `test_the_80_legacy_questions_migrate_exactly`, `test_twenty_new_cases_two_per_gap`, `test_named_suites_nest`, `test_dry_run_plans_are_deterministic` (#699, #700; draft tags cleared, #756) | |
| 2B. Eight configurations tested offline; disabled stages make zero calls | offline-tested | fastlane.py `test_the_run_holds_eight_arms_and_the_control`, `test_a_disabled_stage_makes_no_call` (#701, #705) | |
| 2C. Mock limits, invalid outputs, oversize inputs and restart pass without billing | offline-tested | judge.py `test_subscription_limit_stops_drains_and_resumes_missing_jobs_only`, `test_invalid_output_is_retried_within_the_cap_and_kept`, `test_oversize_passage_and_set_jobs_are_unjudgeable_and_block_completeness`, `test_restart_after_a_crash_mid_request` (#702, #749) | |
| 2D. Four agreed preferences and negative controls tested | offline-tested | scoring.py `test_position_v1_gives_every_intended_preference`; metrics.py `test_appending_junk_never_raises_any_component` (#703, #715) | |
| 2D. Every figure reconciles with raw records | offline-tested | slice.py `test_the_overview_reconciles_with_the_records`, `test_each_stored_score_reconciles_by_hand_with_the_fixture` | |
| 3. One command builds sample artifacts; another opens the dashboard | offline-tested | `theoeval sample`, `theoeval dashboard`; slice.py `test_the_dashboard_command_stops_every_process_it_started` (#706) | |
| 3. CLI help, budget forecast, runbook; existing tests stay green | offline-tested | `docs/eval/runbook.md`; offline.py `test_the_worst_case_bounds_the_expected_cost_stage_by_stage` | |
| 4. Subscription pilot | outstanding | Code and kit on master: `judge/pilot.py`, `docs/eval/trials.md` Trial 1, trials.py `test_a_trials_rehearsal_passes_end_to_end` (#730) | Never run. Carter item 1: Carter confirms extra usage is off, then runs it |
| 4. Judge calibration | outstanding | Tooling: `theoeval/calibration/`, calibration.py (#707, #733, #746, #747, #750) | Never run (Trial 2, then about 570 requests) |
| 4. Approved paid baseline | outstanding | Live path: `theoeval/live.py`, live.py (39 tests) (#712) | No budget approved; Trial 3 has a $10 cap (Carter, 21 Dec), not yet run |
| 4. Controlled comparisons; report uncertainty, failures, examples, Pareto candidates | outstanding | Tools exist (`compare`, `bootstrap.py`, the Overview) | No real data |

## Data contracts and storage

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Typed Python models near the evaluation code | offline-tested | `theoeval/records.py`; contracts.py `test_records_refuse_unknown_fields` | |
| Versioned YAML experiment definitions | outstanding | not found: `plan` builds arms from flags (the `--arms`/`--pipelines` flags in `cli_ops.register`), no `--experiment` | Experiment files and `plan --experiment NAME` (old G25) |
| JSONL question sets | offline-tested | `suites/cases.jsonl`, `new_cases.jsonl`, `diagnostics.jsonl`; suites.py `test_suite_order_is_file_order_and_hashes_are_stable` | |
| Append-only attempts and atomic validated outputs | offline-tested | contracts.py `test_a_run_appends_validated_records_and_is_immutable`, `test_a_torn_last_line_is_skipped_but_corruption_elsewhere_raises` | |
| Parquet tables queried with DuckDB | offline-tested | `theoeval/export.py`; slice.py `test_every_table_reads_back_as_the_records_it_was_exported_from`, `test_a_failed_swap_puts_the_previous_export_back` | |
| Generated runs outside Git; no production database dependency | offline-tested | contracts.py `test_a_run_directory_refuses_to_live_inside_git`; suites.py `test_the_cache_stays_outside_git`; offline.py `test_no_theoeval_module_imports_a_provider_or_database_client` | |
| Case record (ID, question, legacy index, intent, tags, difficulty, mode, scopes, quota, assertions, split, family) | offline-tested | `records.Case`; contracts.py `test_a_focused_case_is_quota_ten_on_one_collection`; suites.py `test_related_paraphrases_share_a_family`; legacy metadata #745, approved (#756) | |
| Manifest record (run, parent, SHA, dirty digest, dataset hashes, corpus, index, embedding, models, prompts, code, seeds, pricing date, versions) | offline-tested | `records.Manifest`; contracts.py `test_only_a_paid_manifest_records_a_cap_and_its_authorizer` | A paid run reads the corpus, index and embedding itself (`corpus_identity.py`, live.py tests); offline runs may still say "unresolved" |
| Attempt record (live/replay/fixture, completion, degradation, fallback, spend, reservations) | offline-tested | `records.Attempt`; contracts.py `test_an_attempt_record_round_trips_through_json`; live.py `test_every_paid_call_is_reserved_and_settled` | |
| Passage record (versioned IDs, anchor, span, reference, content and context hashes, voice, access, lifecycle) | offline-tested | `records.Passage` (`content_sha256`, `context_sha256`); contracts.py `test_a_corrected_attribution_or_changed_card_changes_what_a_judgment_joins_to` | |
| Stage event (ranks, raw score, eligibility, reason, representative, source cap, cutoff) | offline-tested | `records.StageEvent`; contracts.py `test_a_stage_event_says_what_happened_in_the_shape_its_decision_needs`; tracing.py `test_every_event_is_a_valid_stage_event` | Keyword-search events carry ranks only, no raw score (contracts doc "Raw scores (G10)"), by choice: reading `ts_rank` would change production's SQL |
| Provider span (monotonic times, queue, throttle, retries, usage, cache hit, incremental and standalone cost) | offline-tested | `records.ProviderSpan`; contracts.py `test_only_a_paid_span_carries_dollars`; live.py `test_shared_retrieval_is_paid_once_and_carried_by_every_attempt_that_reused_it` | |
| Judgment record (blind hash, subject hash, task, rubric, backend, model, batch, repetition, grade, evidence, flags, abstention) | offline-tested | `records.Judgment`; contracts.py `test_a_judgment_carries_the_grades_its_task_needs`; judge.py `test_uncertain_and_abstained_stay_distinct` | |
| Score record (pinned pool, profile, denominator, missingness, components, paired interval, links) | offline-tested | `records.Score`; scoring.py `test_a_run_rescored_against_its_own_frozen_pool_keeps_its_scores_and_names_the_version`; views.py `test_stored_scores_carry_the_interval_the_quality_view_shows` (#716, #738) | |
| Identity mappings kept in the runner, hidden from the judge | offline-tested | judge.py `test_leak_check_refuses_planted_identities`, `test_preference_sides_swap_on_a_sample_and_map_back` | |
| Content pointers and hashes over full text; exact allowed text resolved locally | offline-tested | calibration.py `test_texts_are_hash_checked`; cardtext.py `test_text_that_does_not_match_its_hash_is_never_shown`; live.py `test_every_recorded_passage_has_its_text_beside_the_records` (#719) | |
| Held, retired or restricted material never exposed; excerpt-only shows the whole stored passage | offline-tested | judge.py `test_ineligible_passages_never_reach_a_judge`; cardtext.py `test_a_passage_that_is_not_live_never_shows_text_even_when_stored`, `test_an_excerpt_only_passage_shows_its_whole_stored_text` (#711) | |
| Changed or unavailable inputs marked; no silent substitution of new text | offline-tested | judge.py `test_a_stale_capture_is_refused`, `test_missing_inputs_refuse_instead_of_closing_jobs`; cardtext.py `test_a_text_that_matches_no_hash_says_so` | |
| Caching: stage-specific fingerprints with defaults, corpus, order, shape, prompts, model, settings, code | offline-tested | suites.py `test_a_fingerprint_needs_exactly_its_declared_inputs`, `test_a_changed_retrieval_model_changes_every_capture_key`, `test_every_stage_code_file_exists` | |
| A weight change invalidates only derived scores; a republish invalidates retrieval | offline-tested | suites.py `test_invalidation_follows_the_stage_chain`, `test_a_plan_changes_with_corpus_defaults_or_suite` | The live identity is resolved for every paid run and part of every capture key; an unnamed corpus is never cached (`test_a_plan_that_does_not_name_its_corpus_is_refused_and_never_cached`) |
| Judgment reuse needs identical question, text, attribution, context and rubric | offline-tested | suites.py `test_judgment_reuse_depends_on_what_was_judged_not_how_it_was_retrieved`; judge.py `test_changed_attribution_is_never_filed_under_the_old_subject` | |
| Batch provenance kept; independent vs batched judgments distinguished | offline-tested | `Judgment.batch_id`, `batch_position`; calibration.py `test_plan_covers_every_condition_without_mixing_questions` | |
| A fresh repetition never reuses the cached draw | offline-tested | suites.py `test_arms_are_interleaved_and_repetitions_are_fresh_draws`; live.py `test_a_degraded_capture_is_not_cached` | |

## Benchmark

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Legacy 80 kept as a named suite | offline-tested | `manifests/legacy-80.json`; suites.py `test_the_80_legacy_questions_migrate_exactly` | |
| 20 new questions, two per gap, across the ten gaps listed | offline-tested | `suites/new_cases.jsonl`; suites.py `test_twenty_new_cases_two_per_gap`, `test_carters_amendments_to_the_new_cases` (#700) | |
| Nested smoke-10 ⊂ development-30 ⊂ full-100, legacy-80 ⊂ full-100 | offline-tested | suites.py `test_named_suites_nest`, `test_a_suite_outside_its_parent_is_refused` | |
| Selection by explicit IDs, tags and modes | offline-tested | suites.py `test_selection_by_ids_tags_and_profiles` | |
| 20 genuinely unseen holdout questions, paraphrases kept together | outstanding | every case is `split: "development"` (112 of 112) | Carter decides who writes them (old C7) |
| Related paraphrases kept in one family | offline-tested | suites.py `test_related_paraphrases_share_a_family`; bootstrap.py `test_families_are_resampled_whole_so_paraphrases_do_not_count_twice` | |
| Prayer example as a separate diagnostic outside the 100 | offline-tested | `diag-prayer`; suites.py `test_diagnostics_stay_outside_the_benchmark` | |
| Late relevance: Augustine (Sermon on the Mount) and Philippians 4:6–7 | offline-tested | prayer fixture; slice.py `test_augustines_sermon_on_the_mount_is_lost_at_the_collection_trim_in_both_arms`; judge.py `test_passage_text_is_never_truncated` | |
| Standard search resolves a fresh visitor's defaults (nine collections), checked against web and API | offline-tested | `suites/fresh_visitor.json` (9 collections); suites.py `test_the_fresh_visitor_search_matches_the_api`, `test_the_recorded_defaults_name_the_web_test_that_checks_them` | |
| New collections reported when they appear | offline-tested | suites.py `test_a_new_collection_or_quota_change_is_reported` | |
| Focus, work, issuer and genre filters, quotas 3/4/5 tested separately | offline-tested | `suites/scenarios.json`; suites.py `test_scenarios_cover_focus_filters_and_quotas`, `test_every_scenario_resolves_to_a_search_the_api_accepts` | |
| Scenarios never silently mixed | offline-tested | suites.py `test_per_case_scenarios_plan_only_their_cases`, `test_a_case_that_fixes_its_quota_is_not_run_at_another` | |
| Repeated variants don't overweight a question | implemented | repetitions averaged per case (`scoring_run.py`); families resampled whole in the bootstrap | Q weighs each paraphrase as one question; the plan doesn't say whether to weigh per family |
| Open questions: no mandatory authors; strong expected references diagnostic only | offline-tested | metrics.py `test_includes_each_work_reports_missing_works_without_penalizing_others` (#745; locked in by #751, expected_works.py) | |
| Strict assertions: exact citation, scope, attribution, lifecycle, access | offline-tested | metrics.py `test_blocks_are_raised_independently_of_any_score`, `test_an_exact_case_needs_its_reference` | |
| Known gaps: abstention and misleading claims tested separately | offline-tested | metrics.py `test_a_gap_reports_abstention_and_misleading_results_separately` | |
| An empty healthy response differs from an infrastructure failure | offline-tested | views.py `test_an_empty_successful_display_scores_zero_not_excluded`; slice.py `test_a_failed_attempt_with_no_provider_call_is_shown_and_disclosed_not_a_500` | |

## Trace every narrowing

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Optional observers in the real runner; tracing off leaves production unchanged | offline-tested | tracing.py `test_traced_and_untraced_runs_match_master_golden`, `test_tracing_off_records_nothing_and_leaves_no_active_trace`, `test_a_failing_recorder_hook_changes_nothing` (#701) | |
| Equivalence proven with fixed provider outputs, incl. failures and partial results | offline-tested | tracing.py `test_tracing_on_decides_what_tracing_off_decides`, `test_a_failed_path_is_a_stage_with_no_passages`; `tests/fixtures/runner_trace_golden.json` | |
| Every stage captured in execution order, query paths through display | offline-tested | tracing.py `test_healthy_run_traces_each_stage_in_order`, `test_retrieval_paths_and_hyde_are_labelled_and_parented`, `test_guarantee_floor_quota_and_display` | |
| Many-to-one merges and attached objections explicit | offline-tested | tracing.py `test_a_merge_chain_names_its_final_survivor`, `test_attached_context_names_its_card` | |
| Raw occurrences per path; unique passages for recall; displayed cards for reader scores | offline-tested | tracing.py `test_fusion_input_ranks_count_each_passage_once`; metrics.py `test_a_repeated_card_is_burden_and_not_a_second_strong_find` | |
| First exclusion with a verifiable reason | offline-tested | contracts.py `test_only_a_cut_is_a_loss_not_a_passage_added_later_or_shown_as_context`; offline.py `test_a_passage_added_back_is_lost_at_its_later_cut` (#710) | |
| Opaque model omissions reported as "not selected" | offline-tested | tracing.py `test_an_opaque_omission_is_not_selected`; slice.py `test_a_listwise_omission_shows_no_invented_reason` | |
| Unavailable evidence, absent retrieval, policy exclusion, ranking and rendering kept apart | offline-tested | tracing.py `test_eligibility_names_why_a_passage_left`; cardtext.py `test_the_runs_own_text_is_read_and_a_missing_text_says_why` | |
| Per case and collection, then macro-averaged across questions | offline-tested | transitions.py `test_a_question_with_many_collections_weighs_one_question`; views.py `test_the_trace_view_weighs_each_question_once_on_the_real_runners_trace` (#714) | The trace page doesn't show the per-collection rows the view serves |
| Grade histograms, pool sizes, unjudged counts, grade 4 / 3+ surviving, share of 0–1 removed; undefined at zero | offline-tested | transitions.py `test_a_stage_with_nothing_to_choose_has_undefined_ratios_not_zero`, `test_an_unjudged_passage_marks_the_figure_approximate_and_counts_as_unjudged` | |
| Discovery by path, unique useful finds, overlap | offline-tested | transitions.py `test_path_discovery_finds_what_only_hyde_returned` | |
| Known evidence absent from every returning arm | outstanding | `missing_known_strong` reports pool evidence one attempt missed (views.py `test_trace_macro_averages_and_names_what_replaced_each_lost_strong_passage`) | Not computed: evidence an earlier run found (a shared, growing pool) but no arm of this run returned; the plan doesn't say where else it comes from |
| A true ablation reruns dependent fusion and selection | offline-tested | path arms: path_arms.py `test_an_arm_asks_for_exactly_its_paths`, `test_each_arm_has_its_own_capture` (#721) | |
| Selection efficiency at k, vs keeping the incoming top k, unconstrained ceiling, approximations labelled | offline-tested | transitions.py `test_listwise_chose_as_well_as_the_best_six_and_better_than_keeping_cohere_order`, `test_dedup_and_source_cap_are_labelled_approximate` | |
| Raw relevance ceiling and redundancy diagnostics | offline-tested | views.py `test_redundancy_counts_repeated_text_and_the_set_judges_repetition_labels` (#725) | |
| High-grade losses beside the retained substitute (redundant, corroborating or distinct) | offline-tested | views.py `test_trace_macro_averages_and_names_what_replaced_each_lost_strong_passage`; `transitions.py:15` | |
| Cost and critical-path delay against the matched bypass | offline-tested | views.py `test_trace_reports_stage_costs_and_the_matched_bypass` (#725) | The trace page doesn't show it yet |

## Judging and billing contract

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Question-isolated jobs from the CLI | offline-tested | judge.py `test_questions_never_mix` | |
| 1. Preflight subscription identity and model without logging secrets | offline-tested | judge.py `test_preflight_passes_and_logs_no_secret`, `test_preflight_refuses_non_subscription_auth`, `test_preflight_refuses_when_claude_reads_another_account`, `test_the_judges_child_never_gets_a_key_whatever_the_operator_set` (#758) | Real run is Trial 1 (Carter item 1). The preflight names the account and refuses another (#758) |
| 1. Opus 5.5 by default (Opus 5.6 since 21 Dec, Carter) | implemented | `judge/backend.py:46` `DEFAULT_MODEL = "claude-opus-5-6"` | Availability unconfirmed until Trial 1 |
| 1. Clean process outside the repo, allowlisted env, no billing variables or project settings | offline-tested | judge.py `test_env_allowlist_drops_billing_variables`, `test_preflight_refuses_a_workdir_inside_git_or_not_empty`, `test_preflight_refuses_billing_settings_before_any_process` | |
| 1. Check for paid extra usage and linked billing | offline-tested | judge.py `test_preflight_needs_the_extra_usage_attestation_and_a_recent_cli`, `test_the_extra_usage_confirmation_must_be_recent` | An operator attestation, not detected: Carter confirms extra usage is off on claude.ai |
| 1. Refuse when subscription-only can't be established; jobs left exportable; no substitution | offline-tested | judge.py `test_queue_refuses_without_preflight_and_leaves_jobs_exportable`, `test_an_answer_served_by_another_model_is_a_breach` | |
| 2. Fresh sessions: no history, instructions, memory, hooks, MCP, files or tools | offline-tested | judge.py `test_judge_command_is_isolated`, `test_preflight_refuses_managed_hooks` | Whether `--safe-mode` works with `-p` is only confirmed by a real session (judging.md) |
| 2. Isolation tested with harmless canaries | offline-tested | judge.py `test_canary_catches_a_session_that_reads_claude_md`, `test_canary_catches_tools_and_api_key_sessions`, `test_canary_catches_any_other_instructions` | |
| 2. Retrieved text treated as quoted data | offline-tested | judge.py `test_render_puts_text_inside_quoted_data_fences` | |
| 2. Only question, rubric, anonymous IDs, text, attribution and visible context reach the judge | offline-tested | judge.py `test_prompts_carry_no_identity_score_or_rank`, `test_no_evaluation_only_field_reaches_a_judge`, `test_leak_check_refuses_planted_identities` | |
| 2. Display order kept only for set and preference tasks | offline-tested | judge.py `test_set_and_preference_keep_display_order_passages_are_shuffled` | |
| 3. Concurrency one by default; configurable limits, job and token ceilings, pause and resume | offline-tested | judge.py `test_job_and_token_ceilings_and_pause`, `test_ceilings_count_earlier_sessions` | |
| 3. Reserve capacity before dispatch; persist validated jobs atomically | offline-tested | judge.py `test_unknown_usage_counts_the_whole_reservation`, `test_a_partly_stored_try_is_judged_again` | |
| 3. On a limit: stop scheduling, drain in-flight jobs, report the rest, resume missing only | offline-tested | judge.py `test_subscription_limit_stops_drains_and_resumes_missing_jobs_only`, `test_limit_with_concurrency_drains_in_flight_jobs` (made deterministic in #749), `test_a_dispatch_that_fails_to_record_stops_and_the_try_in_flight_drains` (#754: a limit always wins, Carter item 4) | The limit message's real wording is unconfirmed until a real session |
| 3. Invalid and uncertain tries kept apart; retries capped; no capacity bought | offline-tested | judge.py `test_invalid_output_is_retried_within_the_cap_and_kept`, `test_repeated_backend_errors_stop_the_run` | |
| 3. Actual usage recorded, else unknown; kept out of production dollars | offline-tested | judge.py `test_interpret_ok_with_usage`; offline forecast prices judge jobs at $0 (`forecast.py:126`) | |
| 4. Never mix questions or truncate text | offline-tested | judge.py `test_questions_never_mix`, `test_passage_text_is_never_truncated` | |
| 4. Split oversized batches between intact passages; unjudgeable blocks complete scoring | offline-tested | judge.py `test_split_between_intact_passages_and_mark_oversize_unjudgeable`, `test_oversize_passage_and_set_jobs_are_unjudgeable_and_block_completeness` | |
| 4. Validate ID coverage, uniqueness, ranges, order mapping and quotations | offline-tested | judge.py `test_valid_passage_output`, `test_set_validation_checks_order_and_first_card`, `test_quote_matching_tolerates_typography_and_elision` | |
| 5. OpenAI flagship as an independent calibration comparator, if a subscription route exists | outstanding | not found: `records.JudgeBackend` is `synthetic \| claude-subscription` (`records.py:75`) | Deferred, as the plan allows; Carter's call (old C9) |
| 5. No automatic paid judging | offline-tested | contracts.py `test_a_subscription_run_never_reaches_a_paid_provider` | |
| Carter item 5: measure real subscription use, time, tokens, batching and cache reuse from the pilots | offline-tested | `judge measure` (`theoeval/judge/measure.py`); judge_measure.py `test_the_report_counts_time_tokens_requests_retries_and_batching`, `test_usage_comes_from_the_hourly_log_around_the_run`, `test_reuse_is_what_planning_left_to_another_judging_run_of_the_pool` (#761) | No real numbers until Trials 1 and 2 (`trials.md`: `judge measure` after each) |

## The three rubrics

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Passage judge: 0–4 grades for the exact intent, independent of other candidates | offline-tested | `judge/rubrics.py`; judge.py `test_rubric_versions_follow_their_text`, `test_valid_passage_output` | Whether real judges grade defensibly is unknown until calibration |
| Passage judge records justification, span, context sufficiency, authority fit, voice risk, span location | offline-tested | `records.Judgment` fields; judge.py `test_invalid_passage_output_invalidates_the_whole_try` | |
| Misleading attribution recorded separately | offline-tested | `Judgment.misleading_attribution`; metrics.py `test_a_misattributed_exact_hit_loses_the_citation_component_and_blocks_promotion` | |
| Raw and displayed context judged separately where stitching changes interpretation | offline-tested | judge.py `test_displayed_grade_of_a_context_free_card_is_its_raw_grade`, `test_a_new_pool_version_keeps_every_context`; views.py `test_reliability_lists_where_the_displayed_context_changes_a_grade` (#726); scoring.py `test_reader_grades_move_yield_and_signal_never_ranked_quality`, `test_a_card_this_attempt_showed_alone_keeps_its_raw_grade` (#752) | R and nDCG use the raw grade, Y and P the displayed one, never both (#752, Carter item 3); the Reliability page shows where they differ (#748). No live run gives a passage a context hash yet, so the displayed grade is unused in practice |
| Set judge: a contribution label per card, with reason and insight | offline-tested | `records.CardContribution`; judge.py `test_set_validation_checks_order_and_first_card` | |
| Set judge: two 0–4 grades, complementarity and holistic | offline-tested | contracts.py `test_a_judgment_carries_the_grades_its_task_needs` | |
| Preference judge: anonymous A/B in display order; A, B or tie with decisive passages | offline-tested | judge.py `test_preference_validation_maps_decisive_cards` | |
| Preference: sides reversed on a sample, mapped back outside the judge, reversals reported | offline-tested | judge.py `test_preference_sides_swap_on_a_sample_and_map_back`; calibration.py `test_a_tie_on_one_side_is_not_a_reversal` | |
| Preference kept apart from the composite | implemented | Q has no preference term (`scoring.py`) | |

## Pooling and reliability

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Pool = union across arms, stages and repetitions per question | offline-tested | judge_captured.py `test_a_shared_pool_plans_only_this_runs_sightings`, `test_every_source_passage_is_held_for_the_set_jobs` | |
| Exact equivalents deduplicated with provenance; independent witnesses never merged by similarity | offline-tested | judge.py `test_pool_dedupes_exact_equivalents_keeps_translations_apart`; scoring.py `test_an_exact_duplicate_under_another_id_is_one_pool_entry` | |
| Freeze a pool version; new finds make a new version; every arm rescored on the same pool | offline-tested | judge.py `test_pools_are_versioned_frozen_and_only_grow`; scoring.py `test_judgments_from_the_judging_run_grade_the_capture_run` (#716); views_frozen.py `test_grades_from_a_judging_run_reach_the_views_once_the_run_is_rescored` (#759) | |
| Recall against known judged evidence; an unknown passage is never grade zero | offline-tested | metrics.py `test_known_recall_is_undefined_without_known_strong_evidence`; judge.py `test_an_unknown_passage_is_never_grade_zero` | |
| Pilot one representative question; estimate job sizes, limits, subscription impact | outstanding | Trial 2 kit (`trials.md:174`); calibration.py `test_forecast_before_any_pilot_and_after_one` | Never run (Carter) |
| Calibration set: ten questions, ~100 pairs, 20 sets, ten comparisons | offline-tested | calibration.py `test_ten_varied_questions`, `test_manifest_meets_its_targets_with_reasons`, `test_a_short_batch_25_is_reported` | |
| Three fresh repeats, a fixed sample extended to five | offline-tested | calibration.py `test_a_fixed_sample_extends_to_five_draws_and_is_reported_apart`, `test_extend_keeps_one_fixed_sample` (#733) | |
| Single vs batches of 5, 10 and 25; same passages compared across batches | offline-tested | calibration.py `test_plan_covers_every_condition_without_mixing_questions` | |
| Late evidence, archaic language, reversed order, rejected voices, duplicate translations, independent testimony | offline-tested | calibration.py `test_manifest_meets_its_targets_with_reasons`, `test_two_digit_years_are_archaic_but_a_day_of_the_month_is_not` (#746) | |
| Use the largest reliable batch | offline-tested | calibration.py `test_the_largest_batch_that_holds_is_proposed_and_none_is_skipped_over`, `test_the_report_proposes_a_batch` (#750) | Carter confirms the agreement threshold (his question 10) |
| Freeze the rubric before baseline | outstanding | | Carter's decision after calibration (rubric, context policy, batch size, profile) |
| Exact and within-one agreement, severe disagreements, weighted kappa, spread, reversals | offline-tested | `calibration/agreement.py`; calibration.py `test_weighted_kappa_known_values`, `test_biased_judge_shows_up_in_every_figure`, `test_perfectly_consistent_judge` | |
| Judge variance, order effects and retrieval variance kept apart | offline-tested | agreement.py batch and order effects (calibration.py `test_biased_judge_shows_up_in_every_figure`); retrieval stability in Reliability (views.py `test_reliability_shows_the_failure_its_retry_and_the_degradation`) | |
| Median grade of odd repeats; every draw kept | offline-tested | `scoring_run.py` `median_low`; judge_repeats.py `test_even_draws_are_refused`; judge.py `test_a_partial_try_is_never_a_draw` | |
| Repeat a random sample plus borderline and influential cases; targeted apart from monitoring | offline-tested | judge_repeats.py `test_monitor_sample_and_influential_cards_are_brought_to_three_draws`, `test_report_keeps_monitor_and_targeted_apart` (#733) | |
| Model agreement stated as consistency, not human validity | implemented | `calibration/agreement.py:16-17` docstring; review guide | |
| Displayed cards judged first; remaining stages labelled incomplete with judged fractions | offline-tested | judge_captured.py `test_displayed_cards_then_sets_then_preferences_then_the_rest`, `test_a_limit_leaves_the_intermediate_passages_unjudged`; views.py `test_a_partly_judged_pool_is_flagged_and_not_ranked` (#713, #724) | |
| Partly judged pools never ranked as complete | offline-tested | views.py `test_the_overview_does_not_rank_an_arm_with_a_partly_judged_pool`; comparable.py `test_a_partly_graded_setup_gets_no_rank_and_is_never_on_the_frontier` (#755) | |
| Forecast remaining jobs before extending coverage | offline-tested | judge_captured.py `test_forecast_names_the_groups`; calibration.py `test_after_judging_the_suggested_ceiling_covers_the_whole_run` | |

## Scoring specification

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Results shown per collection: per-collection metrics and the order assumption documented | outstanding | not found: `views.py` reports transitions per collection, not R/Y/P/Q | Per-collection scores, and a note on how cards from separate collection lists are ordered for scoring |
| Raw observations immutable; versioned, reversible profiles | offline-tested | slice.py `test_an_exploratory_profile_starts_from_the_named_base`; views.py `test_a_local_reweighting_is_labelled_exploratory_and_reranks` | |
| R = 100 × nDCG@10 in display order, ideal from the eligible judged pool; @3 and @5 too | offline-tested | `ndcg` in `scoring.score_open` (`ndcg3`, `ndcg5`); scoring.py `test_the_first_three_components_match_the_plan`; metrics.py `test_no_permutation_of_a_display_beats_the_ideal_order` | |
| Y: yield with exact duplicates earning nothing more | offline-tested | scoring.py `test_an_exact_duplicate_card_earns_nothing_more` | |
| P: original and position-sensitive, both shown | offline-tested | scoring.py `test_position_sensitive_signal_lets_trailing_noise_cost_less_than_interrupting_noise`; slice.py `test_the_position_profile_changes_only_the_signal_component` | |
| C and H from the set judge, with contribution labels | offline-tested | scoring.py `test_set_grades_decide_case_c_for_the_three_distinct_arguments` | |
| Q weights; average repetitions per question, then questions equally | offline-tested | slice.py `test_arms_are_averaged_only_over_the_questions_every_arm_scored` | |
| Every exclusion disclosed | offline-tested | views.py `test_a_question_one_arm_lost_is_disclosed_on_every_arm`; slice.py `test_a_question_one_arm_could_not_score_is_disclosed` | |
| Profiles, pool versions and unequal question sets never compared directly | offline-tested | comparable.py `test_setups_scored_against_different_pools_are_none_of_them_ranked_nor_best`, `test_the_cli_pairs_only_questions_scored_against_the_same_pool_and_says_when_none_are`, `test_the_cli_refuses_another_profile_or_another_scoring_version` (#755); views_frozen.py (#759) | |
| Diagnostics: raw grades, strong precision, weak burden, first strong rank, hit@k, RR, known recall | offline-tested | metrics.py `test_diagnostics_of_a_mixed_display`, `test_an_empty_display_has_no_precision_and_no_hit` | |
| Exact lookup: separate success, rank and citation-correctness profile, no yield | offline-tested | metrics.py `test_exact_lookup_rewards_the_right_card_at_the_top_and_nothing_for_volume` | |
| Gap cases report justified abstention and misleading results separately | offline-tested | metrics.py `test_a_gap_reports_abstention_and_misleading_results_separately` | |
| An empty successful open search with evidence available scores zero | offline-tested | scoring.py `test_an_empty_display_with_relevant_evidence_available_scores_zero`; views.py `test_an_empty_successful_display_scores_zero_not_excluded` (#713) | |
| No relevant evidence in the pool: nDCG undefined, flagged for gap analysis | offline-tested | scoring.py `test_a_pool_with_nothing_relevant_leaves_ranked_quality_undefined`; slice.py `test_a_pool_with_nothing_relevant_is_flagged_for_gap_analysis` | |
| Failures count against reliability; first-attempt and user-experienced results shown; retries never hidden | offline-tested | views.py `test_reliability_shows_the_failure_its_retry_and_the_degradation`, `test_cost_per_success_counts_the_failed_attempts_spend` | |
| Promotion blocked for attribution, rejected-voice, citation, access or rights failures, apart from Q | offline-tested | metrics.py `test_blocks_are_raised_independently_of_any_score`; slice.py `test_a_retired_passage_on_display_earns_nothing_and_is_flagged` | |
| A correctly labelled objection is valid evidence; reader context checked with its reply | offline-tested | metrics.py `test_a_correctly_labelled_objection_is_not_a_voice_block`; cardtext.py `test_attached_context_sits_beside_its_own_card_in_order` | |
| Expected-work checks stay diagnostic (Carter's #745 ruling) | offline-tested | expected_works.py `test_an_unmet_expected_work_changes_no_score_block_or_failure_list`, `test_the_diagnostic_appears_in_no_failure_or_trace_view`; judge.py `test_no_evaluation_only_field_reaches_a_judge` (#751) | |

## Scoring acceptance fixtures

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Cases A, B, B reordered, C, D: first-three points match the plan | offline-tested | scoring.py `test_the_first_three_components_match_the_plan` | |
| Position-sensitive P: left about 59.53, 53.57 when interrupted | offline-tested | scoring.py `test_position_sensitive_signal_lets_trailing_noise_cost_less_than_interrupting_noise` | |
| The four intended preferences hold under position-v1; original misses only B | offline-tested | scoring.py `test_position_v1_gives_every_intended_preference`, `test_original_v1_misses_only_b` (#715) | |
| Mock C and H for C (1 vs 4, H 3 vs 4) and D (3 vs 4) | offline-tested | scoring.py `test_set_grades_decide_case_c_for_the_three_distinct_arguments`, `test_case_d_goes_right_on_complementarity_at_equal_holistic_grades` | |
| Repeated vs independent testimony | offline-tested | scoring.py `test_independent_testimony_earns_yield_a_repeat_does_not` | |
| Requested author scope | outstanding | not found as a scoring test | The `within_scope` assertion is tested (metrics.py `test_blocks_are_raised_independently_of_any_score`), not as an acceptance case |
| Identical grade ordering, a single exact citation, extra junk, late relevant text | offline-tested | scoring.py `test_identical_displays_tie_whatever_their_passages`, `test_a_single_exact_citation_beats_volume_of_weaker_cards`, `test_late_relevant_text_counts_but_less_than_early`; metrics.py `test_appending_junk_never_raises_any_component` | |
| Unseen perturbations and winner sensitivity | offline-tested | scoring.py `test_winner_sensitivity_report`, `test_on_unseen_pairs_a_wider_margin_is_a_steadier_winner` | |
| Expected winners never sent to a judge | offline-tested | judge.py `test_no_evaluation_only_field_reaches_a_judge` | |
| Live judges assign defensible set grades | outstanding | | Needs calibration (Trial 2 onward) |

## Dashboard v1

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Local read-only Next.js UI with a small Python read API | offline-tested | `apps/eval-dashboard/`, `theoeval/readapi.py`; slice.py `test_the_api_reads_only_runs_and_only_by_get` | |
| Binds locally; no credentials, arbitrary file access, telemetry, run controls or edits | offline-tested | `LOCAL = 127.0.0.1`, the `--host` default in `theoeval/__main__.py`; `next.config.ts:3`; slice.py `test_a_run_id_cannot_lead_out_of_the_home` | |
| Synthetic fixtures from day one; fixture and replay indicators | offline-tested | slice.py `test_every_view_carries_the_fixture_indicators`; judgeview.py `test_the_judging_sample_keeps_the_plain_samples_indicators` | |
| Click, double-click shortcut and keyboard navigation | implemented | `components/Fig.tsx:25,79-100`, `LostPassages.tsx` (#718) | No frontend test of the clicks |
| Every number opens definition, numerator, denominator, scope, version, exclusions, observations | offline-tested | views.py `test_every_view_answers_with_indicators_and_drill_down`; plain.py `test_every_figure_the_views_build_has_a_definition` (#727) | |
| Every number shows its uncertainty | offline-tested | trace_drill.py `test_every_figure_carries_an_uncertainty_field`, `test_q_carries_a_seeded_family_bootstrap_interval`, `test_figures_without_an_interval_say_so` (#766, G15) | Only the score and its parts get a range; counts and shares say no range is worked out, and why |
| View types checked against the API's JSON | offline-tested | contract_samples.py `test_every_sample_is_committed_and_keeps_the_apis_shape`; `src/lib/contract.check.ts` (#718) | |
| 1 Overview: leaderboard; Pareto of median latency vs Q, cost as bubble area | offline-tested | views.py `test_the_frontier_holds_no_dominated_arm`; `components/Pareto.tsx` | |
| 1 Overview: accessible table, configurable axes, P95 and reliability | implemented | `Pareto.tsx` x-axis selector, `latency_p95` (`latency_p95` in `views.py`), table in `runs/[runId]/page.tsx` | Only the x-axis is configurable; no test of the page |
| 1 Overview: filter by correctness, budget and cohort before the frontier | offline-tested | overview_filters.py `test_a_cost_cap_sets_arms_aside_before_the_frontier`, `test_blocked_arms_and_a_latency_cap`, `test_a_cohort_repairs_questions_over_its_own_arms` | |
| 1 Overview: an incomparable arm gets no rank | offline-tested | comparable.py `test_every_setup_scored_the_same_way_is_ranked_by_overall_score`, `test_a_partly_graded_setup_gets_no_rank_and_is_never_on_the_frontier` (#755) | |
| 2 Quality: grade histogram, rank curves, components, categories, coverage, regressions | implemented | the Quality view in `views.py` | No test names the histogram, rank curve, categories, collections or regressions |
| 2 Quality: anonymized passages and cited evidence | outstanding | the Quality view shows no passages; the question inspector shows them with arm IDs | Unclear whether the plan means a blind review mode |
| 2 Quality: local weights recompute rankings and frontier, labelled exploratory, with reset; frozen results kept | offline-tested | views.py `test_a_local_reweighting_is_labelled_exploratory_and_reranks`; `components/ProfileBar.tsx` | |
| 3 Trace: stage flow with grade counts, path overlaps, lost high-grade cards | offline-tested | views.py `test_trace_macro_averages_and_names_what_replaced_each_lost_strong_passage`; `trace/page.tsx` | |
| 3 Trace: select a transition to see input/output ranks, substitutes, reason, ceiling | offline-tested | trace_drill.py `test_a_transition_lists_every_passage_with_ranks_decision_and_grade`, `test_ceiling_figures_and_substitutes_match_the_trace_computation` (#766, G11) | The trace page still omits `per_collection`, `stage_costs` and `bypass`, which the API serves |
| 3 Trace: merges shown once, source paths kept, read beside card context | offline-tested | cardtext.py `test_attached_context_sits_beside_its_own_card_in_order`; slice.py `test_a_passage_dropped_on_one_path_but_kept_on_another_is_lost_where_it_finally_went` (#711) | |
| 4 Latency: distribution and per-attempt waterfall, overlapping spans, critical path, queue and throttling | offline-tested | views.py `test_a111s_critical_path_on_the_prayer_fixture_reconciles_by_hand`, `test_parallel_spans_are_never_summed`, `test_the_critical_path_is_named_in_path_order` | |
| 4 Latency: first backend result, first grade 3+ displayed, completion; browser render missing | offline-tested | views.py `test_latency_reports_first_result_and_first_strong_card` (#720) | Browser render is missing by design (in-process runs) |
| 4 Latency: no live speed inferred from replay | offline-tested | live.py `test_a_replayed_attempt_claims_no_latency_or_cost_comparison`; fastlane.py `test_the_run_claims_no_latency_and_no_scores` | |
| 5 Cost: usage × pinned prices by stage, provider, request and attempt | offline-tested | views.py `test_one_synthetic_attempts_bill_reconciles_by_hand` | |
| 5 Cost: shared work once, standalone production cost, per attempt, per success incl. failures | offline-tested | live.py `test_the_cost_view_counts_shared_work_once_and_each_setup_standalone`; views.py `test_cost_per_success_counts_the_failed_attempts_spend` (#740) | |
| 5 Cost: explanations, judge workload and fixture estimates apart | offline-tested | views.py `test_cost_keeps_explanations_apart_and_names_repricing_missing`, `test_a_fixture_without_prices_reports_cost_unknown_not_zero` | |
| 5 Cost: recorded usage repriced at current prices | outstanding | the Cost view in `views.py` lists "costs at today's prices" as missing | Repricing from usage by model |
| 6 Reliability: first attempts, retries, degradations, missing judgments | offline-tested | views.py `test_reliability_shows_the_failure_its_retry_and_the_degradation` | |
| 6 Reliability: quota pauses, judge queue, calibration, position reversals | offline-tested | judgeview.py `test_the_reliability_view_carries_judging_and_reads_nothing_it_writes`, `test_the_calibration_report_is_read_in_the_agreed_shape`, `test_a_report_without_reversal_rate_gets_it_from_its_counts` (#708, #723) | |
| 6 Reliability: overlap, decisive-hit stability, paired differences by question | implemented | `views.py` `_stability`: passage overlap, same first strong card, paired score difference, per question and arm; a table on the Reliability page | No test names stability directly |

## Experiment runner: CLI contract

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| `theoeval validate --suite full-100` | offline-tested | `validate` checks every suite at once, no `--suite` (`validate` in `cli_ops.register`); offline.py `test_every_offline_command_runs_without_the_network` | |
| `theoeval run --fixture prayer --offline` | offline-tested | `run --fixture` is offline by default; fastlane.py `test_the_read_api_lists_and_serves_the_run` | |
| `theoeval dashboard --local` | offline-tested | `dashboard` binds to 127.0.0.1 by default; slice.py `test_the_dashboard_command_stops_every_process_it_started` | |
| `theoeval plan --experiment architecture-v1 --suite development-30` | outstanding | `plan --suite --arms --pipelines` works (suites.py `test_registry_arms_are_resolved_and_bad_ones_reported`) | No `--experiment` and no experiment files (old G25) |
| `theoeval judge --run RUN_ID --backend claude-subscription --resume` | offline-tested | `theoeval judge prepare/judge --run` (subscription is the only backend; re-running resumes); judge_captured.py `test_judge_then_score_the_captured_run` (#724) | |
| `theoeval compare --runs BASELINE CANDIDATE --profile position-v1` | offline-tested | `compare` in `cli_ops.register`; offline.py `test_every_offline_command_runs_without_the_network`; bootstrap.py `test_a_consistent_gain_gets_an_interval_above_zero` (#710) | |
| `theoeval losses --run RUN_ID --stage cohere` | offline-tested | `losses` in `cli_ops.register`; offline.py `test_a_passage_added_back_is_lost_at_its_later_cut` | |
| Dry run by default: arms, invalid combinations, unique captures, live calls, usage range, worst case, cache savings, judge jobs | offline-tested | offline.py `test_the_worst_case_bounds_the_expected_cost_stage_by_stage`, `test_cached_captures_cost_nothing_to_retrieve_but_still_rerank`; suites.py `test_registry_arms_are_resolved_and_bad_ones_reported`; `forecast.py:78` judge jobs | |
| Paid runs need a spend flag, an authorized cap, known prices, bounded calls incl. retries | offline-tested | live.py `test_a_paid_run_refuses_without_a_cap_and_an_authorizer`, `test_an_unpriced_model_refuses_a_paid_run`, `test_an_sdk_retry_settles_the_call_at_its_whole_reservation` | |
| Worst case reserved across concurrent workers before dispatch; stop when the cap can't cover the next request | offline-tested | live.py `test_every_paid_call_is_reserved_and_settled`, `test_an_item_the_cap_cannot_cover_is_not_started`, `test_a_cap_stop_comes_where_the_next_search_no_longer_fits` (#730) | |
| Fresh end-to-end trials kept apart from controlled replay | offline-tested | live.py `test_a_replayed_capture_reranks_exactly_as_a_fresh_run`, `test_a_replayed_attempt_claims_no_latency_or_cost_comparison` | |
| Arms randomized and interleaved | offline-tested | suites.py `test_arms_are_interleaved_and_repetitions_are_fresh_draws` | |

## Experiment order 0–7

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| 0 Offline fixtures | offline-tested | see the steps table | |
| 0 Subscription preflight (real) | outstanding | Trial 1 kit (`trials.md:64`) | Carter item 1 |
| 0 Judge calibration; freeze rubric, context policy, batch sizes, profiles | outstanding | tooling merged (#707, #733, #746, #747, #750) | Trial 2, then the calibration run and Carter's freeze |
| 1 Fresh production baseline, smoke then full-100, within budget | outstanding | live runner (#712, #730) | Run Trial 3 ($10 cap) |
| 1 Identical production repeated independently (three draws); independent HyDE control | outstanding | `--repetitions` and fresh draws exist (suites.py `test_arms_are_interleaved_and_repetitions_are_fresh_draws`); `hyde_cohere_luna_seats10t80_hydesample` in the registry | Not run |
| 2 Eight architecture arms, 000–111, one bit each for HyDE, Cohere, listwise | offline-tested | tracing.py `test_fastlane_arms_toggle_one_stage_per_bit`; fastlane.py `test_every_arm_completes_healthy_and_displays_something` | Not run for real |
| 2 Production pinned as a control; 111 proven to match | offline-tested | fastlane.py `test_111_decides_what_the_control_decides`, `test_111_and_the_control_agree_on_every_traced_decision` | |
| 2 Production fusion order for bypasses; deterministic seats for LLM-only | offline-tested | tracing.py `test_fusion_only_returns_rrf_order_unscored`, `test_listwise_only_seats_each_collection_in_rrf_order` | |
| 2 Access, voice, dedup and display rules kept across arms | offline-tested | fastlane_rules.py `test_every_arm_keeps_the_readers_rules`, `test_every_arm_keeps_the_focused_rules` (#715) | |
| 2 Raw candidates kept upstream of every cut; no larger budget replayed from a smaller capture | offline-tested | capture keys carry the retrieval shape: suites.py `test_arms_with_one_retrieval_shape_share_a_capture`, `test_a_changed_retrieval_default_changes_every_capture_key` | |
| 2 Matched-budget comparison | implemented | Fastlane arms share production's seats (`registry.py:223`) | No test; not run |
| 2 Realistic native budgets for arms without Cohere | outstanding | not found: `FASTLANE_LLM_SEATS = TerminalSeats(10, 80, 25)` | Carter picks the budgets (old C8; contracts doc "Not yet") |
| 3 Seven path combinations, fusion recomputed per subset | offline-tested | path_arms.py `test_there_are_seven_arms_each_the_control_but_for_its_paths`, `test_all_three_paths_at_the_pinned_depth_is_the_control` (#721) | Not run |
| 4 Provider models and effort settings compared per surviving stage | outstanding | registry has older model and effort arms (`hyde6_cohere_luna6_low` and others) | No plan of these comparisons; no dedicated reranker alternative to Cohere |
| 5 Candidate budget sweeps (20/40/…/160) | outstanding | not found | Waits on Carter's choice of budgets (contracts doc "Not yet") |
| 6 Prompt and collection-specific experiments; dynamic stopping vs fixed quotas | outstanding | not found | Nothing built |
| 7 Fresh finalists on full and holdout sets | outstanding | | Needs the holdout set and earlier experiments |
| 7 Paired differences, 95% bootstrap by question or family, repetitions together | offline-tested | bootstrap.py `test_families_are_resampled_whole_so_paraphrases_do_not_count_twice`, `test_the_same_seed_reproduces_the_interval_exactly` | |
| 7 Win/tie/loss, category regressions, severe failures; inconclusive marked | offline-tested | bootstrap.py `test_noise_around_zero_is_inconclusive`; views.py `test_a_gain_inside_the_tie_margin_is_a_tie_not_a_win` | |
| 7 Quality-loss tolerance and latency/cost targets frozen before finalists | outstanding | only `bootstrap.py` `tie_margin = 0.5` | Carter's decision (review-guide "What needs you" 4) |

## Completion checklist

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Incremental PRs with reproduction commands, contracts, offline test output, risks | implemented | PR bodies #696–#749 | |
| Restart after interruption and after subscription exhaustion | offline-tested | judge.py `test_restart_after_a_crash_mid_request`, `test_subscription_limit_stops_drains_and_resumes_missing_jobs_only`; live.py `test_a_stopped_run_resumes_and_carries_its_spend` | |
| Invalid billing environment refused; no judge fallback | offline-tested | judge.py `test_preflight_refuses_billing_settings_before_any_process`, `test_a_breach_needs_a_new_preflight`; contracts.py `test_a_subscription_run_never_reaches_a_paid_provider` | |
| Stale capture invalidation | offline-tested | judge.py `test_a_stale_capture_is_refused`; suites.py `test_the_cache_round_trips_and_refuses_changes` | |
| Anonymization; full late-passage visibility | offline-tested | judge.py `test_prompts_carry_no_identity_score_or_rank`, `test_passage_text_is_never_truncated` | |
| Six views with fixture and replay indicators | offline-tested | views.py `test_every_view_answers_with_indicators_and_drill_down` | |
| One quality score, one critical path and one bill reconciled by hand | offline-tested | views.py `test_a111s_q_on_the_prayer_fixture_reconciles_by_hand`, `test_a111s_critical_path_on_the_prayer_fixture_reconciles_by_hand`, `test_one_synthetic_attempts_bill_reconciles_by_hand` | |
| No live calls in offline CI | offline-tested | offline.py `test_every_offline_command_runs_without_the_network` | |
| All eight arms executable on fixtures; no-op instrumentation parity | offline-tested | fastlane.py `test_every_arm_completes_healthy_and_displays_something`; tracing.py `test_traced_and_untraced_runs_match_master_golden` | |
| Role and access safeguards | offline-tested | fastlane_rules.py `test_every_arm_keeps_the_readers_rules`; judge.py `test_ineligible_passages_never_reach_a_judge` | |
| Exact accounting for lost or merged candidates | offline-tested | tracing.py `test_a_merge_chain_names_its_final_survivor`; contracts.py `test_only_a_cut_is_a_loss_not_a_passage_added_later_or_shown_as_context` | |
| Before asking for money: a manifest and expected and bounded spend | offline-tested | live.py `test_the_approval_shows_the_worst_case_and_the_manifest`; offline.py `test_plan_approval_prints_the_live_runners_approval` | |
| Before asking for money: subscription pilot findings and the conclusions the run supports | outstanding | | Needs Trials 1–2 |
| Final research report: measured vs estimated, lossy stages, next step | outstanding | | Needs real runs |

## Added capability: citation-directed retrieval (#728)

| Capability | Status | Evidence | What's missing |
|---|---|---|---|
| Catalogue at A0, A1, A2: deterministic, versioned, compact, cache-friendly | offline-tested | `app/citations/catalogue.py`; citation_proposer.py `test_levels_nest_and_only_list_the_searched_collections`, `test_the_catalogue_is_deterministic_and_versioned` (#739) | |
| Proposer may return zero citations | offline-tested | citation_proposer.py `test_propose_reads_the_answer_and_allows_none`; citation_arms.py `test_zero_citations_is_an_answer_not_an_error` | |
| Proposer for Luna, Haiku and a configurable frontier model | offline-tested | `theoeval/proposer.py` (`Proposer`, aliases at line 33); citation_run.py `test_with_a_setup_the_proposer_has_its_own_worst_case_in_the_approval`, `test_a_second_run_reuses_the_proposals_and_pays_nothing_for_them` (#757) | Not run: a paid citation run is refused until gate 1 has a budget |
| Deterministic resolver as a reusable corpus capability, wired to no live route | offline-tested | `app/citations/resolver.py`; citations.py `test_the_resolver_imports_no_database_network_or_model_client`, `test_resolves_in_each_scheme` (#737) | |
| Outcome taxonomy; unresolved never all called hallucinations | offline-tested | citations.py `test_every_outcome_is_reachable`, `test_not_found_never_calls_a_missing_work_invented`, `test_a_missing_part_of_a_held_work_is_a_corpus_gap_not_an_invention`; citation_view.py `test_outcomes_are_kept_apart_never_one_hallucination_count` | |
| Resolver diagnostic suite | offline-tested | `suites/citation_resolver.json`; citation_suite.py `test_every_case_gives_its_expected_outcome` (#742) | |
| Resolved passages judged anonymously like the rest | offline-tested | judge_citations.py `test_a_passage_only_a_citation_found_is_judged_like_the_rest` (#731) | |
| Configuration 1 with four downstream choices | offline-tested | citation_arms.py `test_configuration_1_retrieves_nothing_and_reranks_as_chosen` (#734) | |
| 2a fusion, 2b Cohere pool, 2c reserved listwise seats | offline-tested | citation_arms.py `test_2a_citations_vote_in_fusion_as_one_more_family`, `test_2b_substitute_leads_cohere_with_the_citations_within_the_same_calls`, `test_2c_reserves_listwise_seats_past_cohere` | |
| Caps, pool expansion and matched-budget substitution for 2b and 2c | offline-tested | citation_arms.py `test_2b_expand_scores_the_unseen_citations_in_one_more_call_and_keeps_the_rest`, `test_2c_substitution_never_takes_a_collections_only_seat_and_frees_no_more_than_it_fills` | |
| Eligibility, attribution, rights and lifecycle checks kept | offline-tested | citation_arms.py `test_no_arm_lets_an_ineligible_passage_through`, `test_a_scoped_search_admits_no_cited_passage_its_scope_excludes` | |
| Fallback deferred; 1, 3, 5, 8 thresholds and exact-reference queries recorded | offline-tested | citation_view.py `test_fallback_counts_grow_with_the_threshold_and_exact_reference_is_apart` | |
| Full citation lifecycle: proposal, outcome, passages, found by retrieval, survival, grade, display | offline-tested | citation_arms.py `test_the_lifecycle_says_what_became_of_every_citation`; citation_view.py `test_survival_starts_where_the_citations_join` | |
| Incremental latency, tokens and cost | offline-tested | citation_arms.py `test_2b_expansion_reports_its_own_cost_and_time`; citation_view.py `test_time_and_cost_added` | |
| Extra exceptional and strong passages, by collection and category; matched and expanded apart | offline-tested | citation_view.py `test_new_strong_passages_are_counted_against_productions_trace`, `test_breakdowns_by_collection_and_category`, `test_budgets_are_listed_apart_and_production_is_the_reference` (#735) | |
| Citations dashboard view in plain words | offline-tested | `runs/[runId]/citations/page.tsx`; citation_view.py `test_every_citation_figure_has_a_definition_and_plain_words` | |
| Staged screening plan before the full matrix | implemented | `docs/eval/citation-screening.md` (#731, #743, #753) | |
| Citation arms run through the live runner | offline-tested | citation_arms.py `test_citation_arms_refuse_to_run_paid_and_through_the_shared_runner`; citation_run.py `test_citation_arms_run_and_share_one_proposal_per_question`, `test_the_cli_refuses_a_paid_citation_run_in_plain_words` (#757) | Carter: a budget for gate 1 |

---

## What Trials 1–3 would make real-provider-tested

Nothing is real-provider-tested yet. Each trial in `docs/eval/trials.md` would move these
capabilities from offline-tested to real-provider-tested (or show where they fail), and is the
only way to learn the facts named:

**Trial 1, the judge on the prayer example** (Carter's subscription, 7 requests, $0):
- the preflight on a real login: the account named by `CLAUDE_CONFIG_DIR`, the subscription
  with no API key, the exact model, extra usage off, and the lockdown flag (`--safe-mode`)
  working with `-p`;
- a clean judge session (no tools, files, memory or project settings) and the env allowlist;
- the judge queue sending real requests and checking their output (retries, pause and
  resume only if they happen);
- the real wording of the usage-limit message, if the limit is met;
- `judge measure` on real time, tokens and subscription use (Carter item 5);
- `theoeval score` against a real judged pool, and the dashboard showing those grades (#759).

**Trial 2, the first calibration question** (subscription, 17 requests including the safety check; at most 48
judging requests with retries):
- passages judged one at a time and in a batch of 25, so the batch-size rule (#750, Carter's
  question 10) sees real agreement figures;
- set and preference judging both ways round, for order effects;
- the forecast for the full calibration (about 570 requests), from real request sizes.

**Trial 3, one paid live search run** (production on smoke-10, about $0.36, $10 cap):
- the approval sheet on real money, and each call's worst case reserved before it is sent.
  At about $0.36 against $10 the run won't reach the cap, so the stop at the cap stays
  offline-tested unless costs surprise;
- the real search through the platform's recording (stage events, provider spans, latency).
  That recording leaves production's results unchanged stays offline-tested (the tracing
  golden tests); Trial 3 adds only Carter's look at whether the results match TheoCorpus;
- the cost meter against the forecast, at real prices;
- the capture cache keeping the searches for later judging (G23), under the live corpus's
  identity, which the run reads and checks itself (`theoeval/corpus_identity.py`).

## What blocks real use

Two tracks, independent of each other (`trials.md`: Trial 3 does not need Trials 1 and 2).
Steps marked **Carter** are his.

**Judging (the subscription judge):**
1. **Carter:** choose the judging account (`CLAUDE_CONFIG_DIR`, #758), confirm on claude.ai that its extra usage is off, then run Trial 1: the preflight
   and the prayer pilot (`trials.md:64`, 7 subscription requests). Only this can confirm
   four facts: the login is the subscription with no API key, the model is exactly the one
   requested, the lockdown flag works non-interactively, and the wording of the usage-limit
   message.
2. **Carter:** run Trial 2, the first calibration question. The judging measurement report
   (`judge measure`, Carter item 5, #761) reads Trials 1 and 2:
   subscription use, time, tokens, batching and cache reuse. Carter weighs it against his
   own development use.
3. **Carter:** approve the full calibration (about 570 requests; he sees the forecast
   first). Afterwards he freezes the rubric, the context policy (#752, Carter item 3), the
   batch size and the scoring profile.

**Retrieval (paid live search):**
1. **Carter:** the go-ahead for Trial 3, under the $10 cap he set on 21 Dec: one paid run of
   production on smoke-10 (about $0.36 expected). Nothing paid can start without it, and
   Trial 3 runs as `trials.md` writes it.
2. Done: a paid run names the corpus publication, vector index and embedding itself, refuses
   when they disagree or change, and never caches or compares a search whose corpus is unnamed
   (`theoeval/corpus_identity.py`).

**The first experiment after the trials:**
1. **Carter:** the go-ahead for the stabilization study (`docs/eval/stabilization-study.md`): about
   $5.53 of searches under a $10 cap, then three gradings on the subscription. It measures how much
   results move by themselves, and with `--exhaustive` also what the earliest stages lose
   (`docs/eval/exhaustive.md`). Both are offline-tested; neither has run for real.

**Before any real comparison of setups:**
1. Done: the dashboard scores on the frozen pool and gives no rank to a setup that can't be
   compared (#755, #759, Carter item 2). Score every run to be compared on one shared pool
   version (`docs/eval/review-guide.md`).
2. **Carter:** decide the targets before experiments 2–7: the quality loss he would accept,
   latency and cost targets; budgets for setups without Cohere and the budget sweep; who
   writes the 20 holdout questions; whether the old API-key judge is retired; whether to add
   the OpenAI comparator.
3. Code still to build for later experiments (the outstanding rows above list every gap;
   these are the ones experiments 2–7 need):
   - experiment definition files (`plan --experiment`);
   - repricing at today's prices;
   - budget-sweep and native-budget setups;
   - per-collection scores and the order assumption they rest on;
   - known evidence that no setup returned;
   - the requested-author-scope acceptance case;
   - a reranker alternative to Cohere, and model and effort comparisons per stage;
   - prompt, collection-specific and dynamic-stopping experiments.

   The citation run is built (#757); gate 1 needs Carter's budget.
