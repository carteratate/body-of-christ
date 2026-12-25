import math
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.logging_setup import LogFormat

HyDEProvider = Literal["haiku", "luna"]


class Settings(BaseSettings):
    # A key that a removed setting leaves behind in someone's .env must not stop the
    # API from starting, so unknown keys are ignored rather than rejected.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    # "auto" writes readable text to a terminal and one JSON object per line
    # everywhere else (Railway, docker logs); see app/logging_setup.py.
    log_format: LogFormat = Field(
        default="auto", validation_alias="LOG_FORMAT",
    )
    cors_origins: list[str] = Field(
        default=["http://localhost:3000"],
        validation_alias="CORS_ORIGINS",
    )
    database_url: str = Field(validation_alias="DATABASE_URL")
    # `staging` points an in-process run at a staged corpus, read-only (see app/db.py).
    # The deployed app refuses to start with anything but `public` (app/main.py).
    corpus_read_schema: str = Field(default="public", validation_alias="CORPUS_READ_SCHEMA")

    # Supabase / auth
    supabase_project_url: str = Field(validation_alias="SUPABASE_PROJECT_URL")
    supabase_jwt_audience: str = Field(default="authenticated", validation_alias="SUPABASE_JWT_AUDIENCE")
    supabase_jwks_ttl_seconds: int = Field(default=600, validation_alias="SUPABASE_JWKS_TTL_SECONDS")

    # LLM
    anthropic_api_key: str = Field(validation_alias="ANTHROPIC_API_KEY")
    # API keys for per-key HyDE semaphoring
    # Key A (anthropic_api_key) = Bible dedicated
    # Keys B/C/D = non-Bible collections, round-robin per query
    # All default to None; runtime falls back to anthropic_api_key when unset
    anthropic_api_key_b: str | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY_B")
    anthropic_api_key_c: str | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY_C")
    anthropic_api_key_d: str | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY_D")

    # Internal secret — shared with Vercel proxy to reject unauthorized requests
    internal_api_secret: str | None = Field(default=None, validation_alias="INTERNAL_API_SECRET")
    # Keyed pseudonymization for guest IP quota identifiers. Falls back to the
    # internal proxy secret so existing production deployments remain secure;
    # a distinct value allows independent rotation.
    guest_ip_hash_secret: str | None = Field(default=None, validation_alias="GUEST_IP_HASH_SECRET")

    # Qdrant (vector search)
    qdrant_url: str = Field(validation_alias="QDRANT_URL")
    qdrant_api_key: str = Field(validation_alias="QDRANT_API_KEY")
    # The collection, or alias, search reads (corpus cleanup 2.2b). Production reads the
    # alias `chunks_live`, which a publish switches to its new collection. The
    # datapipeline writes through its own `QDRANT_WRITE_COLLECTION`, so the API never
    # reads a collection that is still being built.
    qdrant_read_collection: str = Field(default="chunks", validation_alias="QDRANT_READ_COLLECTION")
    # Quantized vector search. Collections a publish creates are int8-quantized with the
    # originals on disk (`datapipeline/qdrant_schema.py`): HNSW searches the int8 copy for
    # `limit * oversampling` candidates, and `rescore` re-scores them against the
    # originals before the top `limit` are returned. Qdrant ignores both against a
    # collection without quantization. Defaults for every pipeline; `RetrievalConfig`
    # can pin either one for an evaluation arm.
    qdrant_oversampling: float = Field(default=4.0, validation_alias="QDRANT_OVERSAMPLING")
    qdrant_rescore: bool = Field(default=True, validation_alias="QDRANT_RESCORE")

    # OpenAI (embeddings)
    openai_api_key: str = Field(validation_alias="OPENAI_API_KEY")

    # Cohere (optional — rerank_cohere step only)
    cohere_api_key: str | None = Field(default=None, validation_alias="COHERE_API_KEY")

    # RAG models
    embedding_model: str = Field(default="text-embedding-3-large", validation_alias="EMBEDDING_MODEL")
    embedding_dims: int = Field(default=1536, validation_alias="EMBEDDING_DIMS")
    hyde_model: str = Field(default="claude-haiku-4-5", validation_alias="HYDE_MODEL")
    hyde_passage_provider: HyDEProvider = Field(
        default="luna", validation_alias="HYDE_PASSAGE_PROVIDER",
    )
    hyde_genre_provider: HyDEProvider = Field(
        default="luna", validation_alias="HYDE_GENRE_PROVIDER",
    )
    hyde_luna_model: str = Field(default="gpt-5.6-luna", validation_alias="HYDE_LUNA_MODEL")
    # Separate from hyde_luna_model so passages and the Bible genre pick can move
    # independently: the two models pick measurably different genre sets (28/80
    # identical on the eval queries vs 58/80 for 5.6 against itself), while the
    # selector costs ~$0.0002 a search either way.
    hyde_genre_luna_model: str = Field(
        default="gpt-5.6-luna", validation_alias="HYDE_GENRE_LUNA_MODEL",
    )
    # Process-wide cap on in-flight Luna HyDE calls (hyde_luna._semaphore). It is
    # the only HyDE limit on the Luna path, so it sets search throughput: a full
    # 10-collection search makes ~14 calls of ~2.5 s, so 8 capped the whole API at
    # ~13 such searches a minute and ran each one's calls in two rounds. 48 lets
    # every call of a search start at once and puts the ceiling (~80/min) above
    # OpenAI Tier 2's gpt-5.6-luna token budget, which HyDE shares with the
    # listwise rerank (~35-45k tokens reserved a full search together, counting the
    # max_completion_tokens OpenAI charges against TPM, so ~50/min); the
    # provider limit binds instead (reaching it takes ~10 users searching at once,
    # given the 5/min per-user limit). Lower it for an account below Tier 2. The
    # semaphore is per process, so N replicas on one OpenAI org allow 48 x N, and
    # evaluation runs (run_eval_suite, the retrieval lab) draw on the same org's
    # token budget as production: pin a lower value in their environment. It is part
    # of the eval methodology fingerprint, so pinning 8 locally also keeps runs
    # started before this default changed resumable.
    hyde_luna_concurrency: int = Field(default=48, ge=1, validation_alias="HYDE_LUNA_CONCURRENCY")
    rerank_model: str = Field(default="claude-haiku-4-5", validation_alias="RERANK_MODEL")
    evaluate_model: str = Field(default="claude-haiku-4-5", validation_alias="EVALUATE_MODEL")
    # gpt-6-luna with reasoning off (explain.REASONING_EFFORT): a 60-passage blind
    # bake-off scored it 4.67/5 vs 4.19 for gpt-5.4-mini, with 1.7% vs 16.7% of
    # explanations making an unsupported claim, at ~12% of the cost.
    explain_openai_model: str = Field(default="gpt-6-luna", validation_alias="EXPLAIN_OPENAI_MODEL")

    # RAG pipeline
    default_quota: int = Field(default=4, validation_alias="DEFAULT_QUOTA")
    candidate_multiplier: int = Field(default=3, validation_alias="CANDIDATE_MULTIPLIER")

    # --- Rerank thresholds hoisted from module constants ---
    # Defaults are the previous literals exactly; hoisted so the post-enrichment
    # re-tuning pass is a config change rather than a code edit. Annotation+content
    # documents shift reranker score distributions, so these will need revisiting
    # once enrichment lands (nothing breaks loudly — results just quietly include
    # more or fewer passages than intended).
    guarantee_min_score: float = Field(default=0.25, validation_alias="GUARANTEE_MIN_SCORE")
    cohere_include_floor: float = Field(default=0.25, validation_alias="COHERE_INCLUDE_FLOOR")

    # --- Cohere rerank (new code paths only) ---
    # Cohere bills 1 search unit per query + 100 documents, splitting any document
    # over 500 tokens (including the query) into chunks that each count toward that
    # 100. cohere_max_pool caps documents per call; the greedy packer in
    # steps/budget.py keeps the estimated chunk total inside one billing unit.
    cohere_max_pool: int = Field(default=100, validation_alias="COHERE_MAX_POOL")
    cohere_pool_safety: float = Field(default=0.9, validation_alias="COHERE_POOL_SAFETY")
    # Inert for pipelines with RerankConfig.terminal_seats, production included (#235).
    cohere_keep_extra: int = Field(default=3, validation_alias="COHERE_KEEP_EXTRA")
    # Distinct from cohere_include_floor above: this gates which candidates survive
    # Cohere to reach the LLM pool in `both` mode (BOOSTED Stage 4).
    cohere_keep_score_floor: float = Field(default=0.30, validation_alias="COHERE_KEEP_SCORE_FLOOR")
    cohere_max_tokens_per_doc: int = Field(default=1500, validation_alias="COHERE_MAX_TOKENS_PER_DOC")
    # Per-search cap on concurrent Cohere calls (one call per collection). 10 is
    # the collection count, so an all-collections search reranks in one round
    # instead of three. Account-wide pacing is cohere_max_calls_per_minute.
    cohere_concurrency: int = Field(default=10, validation_alias="COHERE_CONCURRENCY")
    # Client-side throttle. Cohere Trial keys allow 10 requests/minute; Production
    # keys allow 1000. Per-collection fan-out issues one call per collection, so a
    # multi-pipeline batch run trips a Trial limit almost immediately — and a 429
    # degrades that collection to unreranked RRF order, which silently corrupts any
    # evaluation. Set to 0 to disable throttling entirely.
    #
    # The default matches the Production key the deployed API uses. It was 10
    # (the Trial limit), and because production never set the variable, one
    # 10-collection search consumed the whole minute for every user. A Trial key
    # must now set 10 explicitly. The counter is per process, so N replicas
    # sharing one key need 1000 / N.
    cohere_max_calls_per_minute: int = Field(
        default=1000, validation_alias="COHERE_MAX_CALLS_PER_MINUTE",
    )
    # Bounded retry on 429 only. Other errors fail fast to the RRF fallback.
    cohere_max_retries_429: int = Field(default=4, validation_alias="COHERE_MAX_RETRIES_429")
    # Synthetic score band for a collection whose Cohere call failed. Above the
    # include floors (0.25/0.30) so the collection is still represented, but below
    # what a genuinely strong Cohere match earns so an UNRERANKED collection cannot
    # outrank reranked ones. These values reach the UI and retrievals.reranker_score.
    cohere_fallback_score_base: float = Field(
        default=0.40, validation_alias="COHERE_FALLBACK_SCORE_BASE",
    )

    # --- LLM rerank ---
    # These two are inert for pipelines with RerankConfig.terminal_seats, production
    # included (#235): the seat rule sizes the pool and its cap never trims.
    llm_pool_global_cap: int = Field(default=40, validation_alias="LLM_POOL_GLOBAL_CAP")
    llm_pool_floor_per_col: int = Field(default=2, validation_alias="LLM_POOL_FLOOR_PER_COL")
    llm_rerank_max_tokens: int = Field(default=8192, validation_alias="LLM_RERANK_MAX_TOKENS")
    listwise_include_floor: float = Field(default=0.30, validation_alias="LISTWISE_INCLUDE_FLOOR")
    # Warn below this fraction of the pool being scored. A model that filters rather
    # than scores silently shrinks the result set and makes a provider A/B compare
    # two different tasks.
    listwise_min_coverage: float = Field(default=0.90, validation_alias="LISTWISE_MIN_COVERAGE")
    # Synthetic band for a collection the LLM failed to score, mirroring
    # cohere_fallback_score_base. Above the include floor so the collection is still
    # represented; below real scores so an UNSCORED collection cannot outrank scored
    # ones after the global sort.
    llm_fallback_score_base: float = Field(
        # Synthetic ordering only. Keep below the minimum genuine included LLM
        # score so a failed collection cannot outrank a healthy one.
        default=0.24, validation_alias="LLM_FALLBACK_SCORE_BASE",
    )
    # Changed from gpt-5.6-luna at medium reasoning (Experiment 007): about 8 s faster
    # and half the price, quality not clearly different. Runs at
    # `openai_provider.REASONING_EFFORT`, so roll back both together, not this alone.
    rerank_luna_model: str = Field(default="gpt-6-luna", validation_alias="RERANK_LUNA_MODEL")

    # Hard deadline for one judge call. The judge streams, so this bounds a stuck
    # request rather than normal generation; a batch suite must not stall on one
    # query. Exceeding it falls back to zero scores for that query, which is visible
    # in the report rather than silent.
    judge_timeout_s: float = Field(default=180.0, validation_alias="JUDGE_TIMEOUT_S")
    # Required by resumable evaluation batches. These deliberately describe the
    # deployed code and indexed corpus, which ordinary model/config fingerprints
    # cannot infer when the service remains at the same URL across a rollout.
    evaluation_build_id: str | None = Field(
        default=None, validation_alias="EVALUATION_BUILD_ID",
    )
    evaluation_corpus_id: str | None = Field(
        default=None, validation_alias="EVALUATION_CORPUS_ID",
    )

    # --- Dynamic retrieval sizing ---
    retrieval_k_min: int = Field(default=10, validation_alias="RETRIEVAL_K_MIN")
    retrieval_k_max: int = Field(default=60, validation_alias="RETRIEVAL_K_MAX")

    # RRF rank-bias constant: the default every pipeline that does not pin its own
    # `rrf_k` merges with. See `rag/steps/rrf.py` for what the value trades off and
    # `RetrievalConfig.rrf_k` for the per-pipeline override that makes it an
    # ablation axis rather than a global.
    rrf_k: int = Field(default=20, validation_alias="RRF_K")

    # Rate limiting (~7 LLM calls per search)
    rate_limit_search_per_minute: int = Field(default=5, validation_alias="RATE_LIMIT_SEARCH_PER_MINUTE")
    daily_search_quota: int = Field(default=30, validation_alias="DAILY_SEARCH_QUOTA")

    @field_validator("supabase_project_url", mode="before")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @field_validator("app_env", mode="before")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {sorted(allowed)}, got {v!r}")
        return v

    @field_validator(
        "default_quota",
        "candidate_multiplier",
        "embedding_dims",
        "cohere_max_pool",
        "cohere_max_tokens_per_doc",
        "cohere_concurrency",
        "llm_pool_global_cap",
        "llm_pool_floor_per_col",
        "llm_rerank_max_tokens",
        "retrieval_k_min",
        "retrieval_k_max",
        "rrf_k",
        "rate_limit_search_per_minute",
        "daily_search_quota",
    )
    @classmethod
    def positive_pipeline_integer(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("pipeline limits and concurrency values must be positive")
        return value

    @field_validator(
        "cohere_max_calls_per_minute",
        "cohere_max_retries_429",
        "cohere_keep_extra",
    )
    @classmethod
    def nonnegative_pipeline_integer(cls, value: int) -> int:
        if value < 0:
            raise ValueError("Cohere rate and retry values must be nonnegative")
        return value

    @field_validator(
        "guarantee_min_score",
        "cohere_include_floor",
        "cohere_keep_score_floor",
        "listwise_include_floor",
        "listwise_min_coverage",
        "cohere_fallback_score_base",
        "llm_fallback_score_base",
    )
    @classmethod
    def unit_interval(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("score thresholds must be between 0 and 1")
        return value

    @field_validator("qdrant_oversampling")
    @classmethod
    def oversampling_at_least_one(cls, value: float) -> float:
        if not math.isfinite(value) or value < 1.0:
            raise ValueError("QDRANT_OVERSAMPLING must be a finite number of at least 1.0")
        return value

    @field_validator("cohere_pool_safety")
    @classmethod
    def valid_pool_safety(cls, value: float) -> float:
        if not 0.0 < value <= 1.0:
            raise ValueError("COHERE_POOL_SAFETY must be greater than 0 and at most 1")
        return value

    @model_validator(mode="after")
    def validate_pipeline_ranges(self):
        if self.retrieval_k_min > self.retrieval_k_max:
            raise ValueError("RETRIEVAL_K_MIN cannot exceed RETRIEVAL_K_MAX")
        if self.llm_pool_floor_per_col > self.llm_pool_global_cap:
            raise ValueError(
                "LLM_POOL_FLOOR_PER_COL cannot exceed LLM_POOL_GLOBAL_CAP"
            )
        return self


settings = Settings()
