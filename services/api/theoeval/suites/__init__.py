"""Question suites, search scenarios, execution plans, cache fingerprints and restart
recovery (#689, step 2A of #686).

- ``suite``         the benchmark cases (legacy-80 migrated exactly; the 20 new ones in
                    ``new_cases.jsonl``) and the named suites
                    smoke-10 ⊂ development-30 ⊂ full-100, legacy-80 ⊂ full-100;
- ``defaults``      the fresh visitor's search, checked against the API (and, by the web's
                    own test, against the web's request);
- ``scenarios``     fresh visitor, quotas 3/4/5, focused, and work, issuer and genre filters;
- ``plan``          the deterministic execution plan and its dry run;
- ``fingerprints``  stage-specific cache keys; ``cache`` the store they key;
- ``recovery``      what a resumed run still has to do.

``python -m theoeval.suites validate`` checks the suites; ``python -m theoeval plan`` prints
dry-run plans.
"""
