# Integrity Risk V2: Evidence-Aware and Explainable Assessment

## Purpose and boundary

Integrity Risk is a source-level screening indicator. It estimates whether the available batch contains observable patterns associated with low independence or possible coordination. It does not prove that content is false, that a specific account is automated, or that market manipulation occurred.

The V2 design makes four claims that can be tested:

1. The same input always produces the same result.
2. Every displayed risk can be reconciled to factor values and configured coefficients.
3. Missing metadata is reported as uncertainty rather than treated as evidence of safety.
4. Controlled coordination signals increase risk in the expected direction.

Real-world classification accuracy cannot be claimed until representative labelled data and an agreed client validation protocol are available.

## Evidence-aware calculation

Each factor has a configured coefficient. For an observed factor:

`factor contribution = factor value * factor coefficient`

For an unavailable factor, V2 uses a documented neutral prior of `0.30`:

`unobserved contribution = 0.30 * factor coefficient`

The effective Integrity Risk is the sum of all factor contributions. Integrity Reliability is:

`max(0.05, 1 - effective Integrity Risk)`

The page also reports:

- **Observed Risk**: weighted risk from factors that have usable evidence, normalised by their available coefficient weight.
- **Evidence Coverage**: `75% * available factor weight + 25% * sample adequacy`.
- **Possible Range**: the minimum and maximum risk if every unavailable factor were respectively zero or one.
- **Factor Contribution**: the exact amount each observed value or neutral prior adds to the effective risk.

## News factors

- Publisher concentration: 25%. Uses direct ownership when available and publisher/domain concentration as a labelled proxy otherwise.
- Content dependence: 25%. Measures how much the batch collapses into repeated or near-duplicate text clusters.
- Narrative coordination: 25%. Combines dominant narrative share, sentiment alignment and a short publication-time burst.
- Sentiment skew: 15%. Requires strong aligned sentiment together with dependence or coordination evidence.
- Conflict of interest: 10%. Evaluated only when relationship and evidence fields are present.

## Social factors

- Account authenticity: 25%. Uses account age, karma and posting-frequency fields when available.
- Content and timing coordination: 25%. Combines repeated content, a short posting burst and distinct-author spread.
- Engagement anomaly: 20%. Measures concentration by top posts, authors and duplicate-content clusters.
- Author concentration: 15%. Uses normalised Herfindahl concentration plus the dominant-author share.
- Sentiment skew: 15%. Requires aligned extreme sentiment together with coordination or engagement evidence.

## Reproducible scenario validation

The page generates three deterministic eight-post datasets from the displayed seed. The default seed is `safecapitai-social-integrity-v2-default`, and the **Refresh test seed** button generates a new seed and new values while retaining the same scenario constraints:

- Baseline discussion: distinct content, established accounts, mixed sentiment and distributed timing.
- Content/timing anomaly only: repeated content in a short burst, but established accounts and balanced engagement.
- Known coordinated input: repeated content, short timing, new low-karma accounts and concentrated engagement.

Automated tests require the ordering:

`baseline risk < content/timing anomaly risk < multi-signal coordinated risk`

The same seed always reproduces the same posts and scores. Different seeds vary text templates, author identifiers, dates, timing gaps, engagement, account metadata and sentiment strength. The page displays a PASS/FAIL ordering check and retains the previous three refreshed runs for comparison.

Each controlled scenario now exposes its eight generated posts in an expandable table, including content, author, timestamp, engagement, sentiment and account metadata. This makes the exact model input visible instead of presenting only the resulting score.

The fourth **Live Sample Validation** group samples up to eight posts without replacement from the current Reddit API response. Refreshing the seed selects a new deterministic sample from that same batch. It uses the production Social Integrity Risk calculation, displays unavailable API fields as `N/A`, and remains outside the three-scenario PASS/FAIL ordering because real posts are observational rather than controlled ground truth.

The automated suite verifies the expected ordering across 40 independent seeds. It also verifies same-seed repeatability, cross-seed variation, contribution reconciliation, missing-data treatment and score-attribution reconciliation.

## Explainability panels

- **Source cards** show Effective Integrity Risk, Integrity Reliability, Evidence Coverage and Possible Range.
- **Final score contribution by source** shows `source sentiment * Final Weight`; the signed bars sum to the Overall Sentiment Score.
- **Weight adjustment path** shows Dynamic Base Weight, the value after Data Quality Risk, the value after Integrity Risk and Final Weight after normalisation.
- **Risk factor contribution** switches between sources and shows the weighted contribution of each factor. Grey indicates an unavailable factor using the neutral prior.
- **Integrity Risk Breakdown** shows raw factor values, exact contributions, evidence counts, coverage and limitations.
- **Controlled Integrity Risk scenario** demonstrates repeatability and directional sensitivity without claiming real-world detection accuracy.

## Remaining validation work

The current implementation is transparent and internally verifiable, but external reliability still requires:

- A client-approved labelled set of organic, coordinated and ambiguous batches.
- Threshold calibration against false-positive and false-negative costs.
- Time-window backtesting across several assets and market regimes.
- Additional metadata such as account history, publisher ownership and verified conflict relationships.
- Monitoring for distribution drift and periodic coefficient review.
