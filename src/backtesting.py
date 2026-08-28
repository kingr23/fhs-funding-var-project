import numpy as np
import pandas as pd

from scipy.stats import chi2


# ---------------------------------------------------------
# 1. Safe Bernoulli log-likelihood
# ---------------------------------------------------------

def safe_bernoulli_log_likelihood(
    successes,
    total,
    probability,
):
    """
    Calculate the Bernoulli log-likelihood while
    protecting against log(0).
    """

    if total == 0:
        return 0.0

    probability = np.clip(
        probability,
        1e-12,
        1 - 1e-12,
    )

    failures = total - successes

    return (
        successes * np.log(probability)
        + failures * np.log(
            1 - probability
        )
    )


# ---------------------------------------------------------
# 2. VaR backtesting tests
# ---------------------------------------------------------

def var_backtesting_tests(
    results,
    confidence_level=0.99,
):
    """
    Run:

    1. Kupiec unconditional coverage test
    2. Christoffersen independence test
    3. Christoffersen conditional coverage test

    Parameters
    ----------
    results : pandas.DataFrame
        Must contain:
        - forecast_date
        - exceedance

    confidence_level : float
        VaR confidence level.

    Returns
    -------
    test_results : pandas.DataFrame

    transition_counts : pandas.DataFrame
    """

    required_columns = [
        "forecast_date",
        "exceedance",
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in results.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing backtesting columns: "
            f"{missing_columns}"
        )

    backtest = (
        results
        .dropna(
            subset=["exceedance"]
        )
        .sort_values(
            "forecast_date"
        )
        .copy()
    )

    hits = (
        backtest["exceedance"]
        .astype(int)
        .to_numpy()
    )

    number_of_forecasts = len(hits)

    if number_of_forecasts == 0:
        raise ValueError(
            "No valid forecasts are available "
            "for backtesting."
        )

    number_of_exceedances = int(
        hits.sum()
    )

    expected_probability = (
        1 - confidence_level
    )

    observed_probability = (
        number_of_exceedances
        / number_of_forecasts
    )


    # -----------------------------------------------------
    # Kupiec unconditional coverage test
    # -----------------------------------------------------

    null_log_likelihood = (
        safe_bernoulli_log_likelihood(
            number_of_exceedances,
            number_of_forecasts,
            expected_probability,
        )
    )

    alternative_log_likelihood = (
        safe_bernoulli_log_likelihood(
            number_of_exceedances,
            number_of_forecasts,
            observed_probability,
        )
    )

    kupiec_statistic = -2 * (
        null_log_likelihood
        - alternative_log_likelihood
    )

    kupiec_pvalue = chi2.sf(
        kupiec_statistic,
        df=1,
    )


    # -----------------------------------------------------
    # Christoffersen transition counts
    # -----------------------------------------------------

    previous_hits = hits[:-1]
    current_hits = hits[1:]

    n00 = int(
        np.sum(
            (previous_hits == 0)
            & (current_hits == 0)
        )
    )

    n01 = int(
        np.sum(
            (previous_hits == 0)
            & (current_hits == 1)
        )
    )

    n10 = int(
        np.sum(
            (previous_hits == 1)
            & (current_hits == 0)
        )
    )

    n11 = int(
        np.sum(
            (previous_hits == 1)
            & (current_hits == 1)
        )
    )

    total_transitions = (
        n00
        + n01
        + n10
        + n11
    )

    unconditional_hit_probability = (
        (n01 + n11)
        / total_transitions
    )

    probability_after_no_hit = (
        n01 / (n00 + n01)
        if (n00 + n01) > 0
        else 0
    )

    probability_after_hit = (
        n11 / (n10 + n11)
        if (n10 + n11) > 0
        else 0
    )


    # -----------------------------------------------------
    # Christoffersen independence test
    # -----------------------------------------------------

    independent_log_likelihood = (
        safe_bernoulli_log_likelihood(
            n01,
            n00 + n01,
            unconditional_hit_probability,
        )
        +
        safe_bernoulli_log_likelihood(
            n11,
            n10 + n11,
            unconditional_hit_probability,
        )
    )

    dependent_log_likelihood = (
        safe_bernoulli_log_likelihood(
            n01,
            n00 + n01,
            probability_after_no_hit,
        )
        +
        safe_bernoulli_log_likelihood(
            n11,
            n10 + n11,
            probability_after_hit,
        )
    )

    independence_statistic = -2 * (
        independent_log_likelihood
        - dependent_log_likelihood
    )

    independence_pvalue = chi2.sf(
        independence_statistic,
        df=1,
    )


    # -----------------------------------------------------
    # Conditional coverage test
    # -----------------------------------------------------

    conditional_coverage_statistic = (
        kupiec_statistic
        + independence_statistic
    )

    conditional_coverage_pvalue = chi2.sf(
        conditional_coverage_statistic,
        df=2,
    )


    # -----------------------------------------------------
    # Results table
    # -----------------------------------------------------

    test_results = pd.DataFrame(
        {
            "test_name": [
                "Kupiec unconditional coverage",
                "Christoffersen independence",
                "Conditional coverage",
            ],
            "statistic": [
                kupiec_statistic,
                independence_statistic,
                conditional_coverage_statistic,
            ],
            "p_value": [
                kupiec_pvalue,
                independence_pvalue,
                conditional_coverage_pvalue,
            ],
        }
    )

    test_results["rejected"] = (
        test_results["p_value"]
        < 0.05
    )


    # -----------------------------------------------------
    # Transition counts
    # -----------------------------------------------------

    transition_counts = pd.DataFrame(
        {
            "transition": [
                "0 to 0",
                "0 to 1",
                "1 to 0",
                "1 to 1",
            ],
            "count": [
                n00,
                n01,
                n10,
                n11,
            ],
        }
    )

    return (
        test_results,
        transition_counts,
    )


# ---------------------------------------------------------
# 3. Non-overlapping samples
# ---------------------------------------------------------

def test_all_nonoverlap_offsets(
    results,
    horizon=10,
    confidence_level=0.99,
):
    """
    Test all possible non-overlapping starting offsets.

    For a 10-day horizon this creates offsets:
    0, 1, 2, ..., 9.
    """

    offset_records = []

    results = (
        results
        .sort_values(
            "forecast_date"
        )
        .reset_index(drop=True)
    )

    for sample_offset in range(
        horizon
    ):

        sample = (
            results
            .iloc[
                sample_offset::horizon
            ]
            .reset_index(drop=True)
        )

        tests, _ = (
            var_backtesting_tests(
                sample,
                confidence_level=(
                    confidence_level
                ),
            )
        )

        for _, row in tests.iterrows():

            offset_records.append(
                {
                    "sample_offset":
                        sample_offset,

                    "forecasts":
                        len(sample),

                    "exceedances":
                        int(
                            sample[
                                "exceedance"
                            ].sum()
                        ),

                    "exceedance_rate":
                        float(
                            sample[
                                "exceedance"
                            ].mean()
                        ),

                    "test_name":
                        row["test_name"],

                    "statistic":
                        row["statistic"],

                    "p_value":
                        row["p_value"],

                    "rejected":
                        bool(
                            row["rejected"]
                        ),
                }
            )

    return pd.DataFrame(
        offset_records
    )