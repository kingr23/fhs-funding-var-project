import re
import time
import warnings

import numpy as np
import pandas as pd

from arch import arch_model


# ---------------------------------------------------------
# 1. Prepare modelling data
# ---------------------------------------------------------

def prepare_fhs_model_data(data):
    """
    Prepare funding-spread data for the FHS model.

    Required columns:
    - date
    - spread_change_bp
    - realised_10d_loss_bp
    """

    required_columns = [
        "date",
        "spread_change_bp",
        "realised_10d_loss_bp",
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in data.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {missing_columns}"
        )

    model_data = (
        data[required_columns]
        .dropna(
            subset=["spread_change_bp"]
        )
        .sort_values("date")
        .reset_index(drop=True)
    )

    return model_data


# ---------------------------------------------------------
# 2. Extract AR(3)-GARCH parameters
# ---------------------------------------------------------

def extract_ar3_garch_parameters(fitted_result):
    """
    Extract parameters required to simulate an
    AR(3)-GARCH(1,1) process.
    """

    params = fitted_result.params

    # Constant in the AR mean equation
    if "Const" in params.index:
        constant = float(
            params["Const"]
        )

    elif "mu" in params.index:
        constant = float(
            params["mu"]
        )

    else:
        constant = 0.0

    # Find the three AR coefficients
    ar_parameters = []

    for parameter_name, parameter_value in params.items():

        name = str(parameter_name)

        match = re.search(
            r"\[(\d+)\]$",
            name,
        )

        is_volatility_parameter = name.startswith(
            (
                "alpha",
                "beta",
                "gamma",
            )
        )

        if match and not is_volatility_parameter:

            lag_number = int(
                match.group(1)
            )

            if lag_number in [1, 2, 3]:

                ar_parameters.append(
                    (
                        lag_number,
                        float(parameter_value),
                    )
                )

    ar_parameters.sort(
        key=lambda item: item[0]
    )

    if len(ar_parameters) != 3:

        raise ValueError(
            "Could not identify all three "
            "AR coefficients. "
            f"Parameters found: "
            f"{list(params.index)}"
        )

    ar_coefficients = np.array(
        [
            value
            for _, value in ar_parameters
        ],
        dtype=float,
    )

    omega = float(
        params["omega"]
    )

    alpha = float(
        params["alpha[1]"]
    )

    beta = float(
        params["beta[1]"]
    )

    return {
        "constant": constant,
        "ar_coefficients": ar_coefficients,
        "omega": omega,
        "alpha": alpha,
        "beta": beta,
        "persistence": alpha + beta,
    }


# ---------------------------------------------------------
# 3. Simulate FHS paths
# ---------------------------------------------------------

def simulate_fhs_paths(
    fitted_result,
    estimation_window,
    horizon,
    n_simulations,
    random_seed,
):
    """
    Simulate future funding-spread changes using
    filtered historical shocks and the fitted
    AR(3)-GARCH(1,1) model.

    Returns
    -------
    numpy.ndarray
        One cumulative spread loss for each
        simulated path.
    """

    parameters = (
        extract_ar3_garch_parameters(
            fitted_result
        )
    )

    constant = parameters[
        "constant"
    ]

    ar_coefficients = parameters[
        "ar_coefficients"
    ]

    omega = parameters[
        "omega"
    ]

    alpha = parameters[
        "alpha"
    ]

    beta = parameters[
        "beta"
    ]

    # Historical standardised residuals are the
    # filtered shocks used by FHS.
    shock_pool = pd.Series(
        fitted_result.std_resid
    ).dropna().to_numpy(
        dtype=float
    )

    shock_pool = shock_pool[
        np.isfinite(shock_pool)
    ]

    if len(shock_pool) < 30:

        raise ValueError(
            "Too few valid standardised "
            "residuals."
        )

    # Re-centre the filtered shocks
    shock_pool = (
        shock_pool
        - shock_pool.mean()
    )

    shock_standard_deviation = (
        shock_pool.std(ddof=1)
    )

    if shock_standard_deviation <= 0:

        raise ValueError(
            "The standardised residuals "
            "have no variation."
        )

    # Rescale to unit standard deviation
    shock_pool = (
        shock_pool
        / shock_standard_deviation
    )

    rng = np.random.default_rng(
        random_seed
    )

    # Draw one filtered historical shock for
    # every simulated path and future day.
    simulated_shocks = rng.choice(
        shock_pool,
        size=(
            n_simulations,
            horizon,
        ),
        replace=True,
    )

    simulated_changes = np.empty(
        shape=(
            n_simulations,
            horizon,
        ),
        dtype=float,
    )

    history = np.asarray(
        estimation_window,
        dtype=float,
    )

    if len(history) < 3:

        raise ValueError(
            "At least three historical "
            "values are required."
        )

    # Columns represent:
    # lag 1, lag 2 and lag 3
    lag_values = np.tile(
        history[-1:-4:-1],
        (
            n_simulations,
            1,
        ),
    )

    residual_series = pd.Series(
        fitted_result.resid
    ).dropna()

    volatility_series = pd.Series(
        fitted_result.conditional_volatility
    ).dropna()

    previous_residual = np.full(
        n_simulations,
        float(
            residual_series.iloc[-1]
        ),
    )

    previous_variance = np.full(
        n_simulations,
        float(
            volatility_series.iloc[-1]
            ** 2
        ),
    )

    # Simulate each future day
    for step in range(horizon):

        # GARCH variance forecast
        current_variance = (
            omega
            + alpha
            * previous_residual**2
            + beta
            * previous_variance
        )

        current_variance = np.maximum(
            current_variance,
            1e-12,
        )

        # AR(3) mean forecast
        current_mean = (
            constant
            + lag_values
            @ ar_coefficients
        )

        # Convert sampled filtered shock
        # into today's residual.
        current_residual = (
            np.sqrt(
                current_variance
            )
            * simulated_shocks[
                :,
                step,
            ]
        )

        current_change = (
            current_mean
            + current_residual
        )

        simulated_changes[
            :,
            step,
        ] = current_change

        # Update AR(3) lags
        lag_values[:, 2] = (
            lag_values[:, 1]
        )

        lag_values[:, 1] = (
            lag_values[:, 0]
        )

        lag_values[:, 0] = (
            current_change
        )

        # Update GARCH information
        previous_residual = (
            current_residual
        )

        previous_variance = (
            current_variance
        )

    # Positive cumulative spread changes
    # represent funding-spread losses.
    path_losses_bp = (
        simulated_changes.sum(
            axis=1
        )
    )

    return path_losses_bp


# ---------------------------------------------------------
# 4. Rolling FHS model
# ---------------------------------------------------------

def run_rolling_fhs(
    data,
    window_size=750,
    horizon=10,
    confidence_level=0.99,
    n_simulations=10_000,
    base_seed=42,
    max_forecasts=None,
    progress_interval=25,
):
    """
    Produce rolling FHS VaR forecasts using an
    AR(3)-GARCH(1,1)-Student-t model.

    The default parameters represent the selected
    750-day FHS specification.
    """

    records = []

    start_time = time.time()

    valid_forecast_indices = [
        index
        for index in range(
            window_size,
            len(data),
        )
        if pd.notna(
            data.loc[
                index,
                "realised_10d_loss_bp",
            ]
        )
    ]

    if max_forecasts is not None:

        valid_forecast_indices = (
            valid_forecast_indices[
                :max_forecasts
            ]
        )

    total_forecasts = len(
        valid_forecast_indices
    )

    print(
        f"Forecasts to estimate: "
        f"{total_forecasts}"
    )

    print(
        f"Window size: {window_size}"
    )

    print(
        f"Forecast horizon: "
        f"{horizon}"
    )

    print(
        f"Confidence level: "
        f"{confidence_level:.2%}"
    )

    print(
        f"Simulations per forecast: "
        f"{n_simulations:,}"
    )

    for (
        forecast_number,
        forecast_index,
    ) in enumerate(
        valid_forecast_indices,
        start=1,
    ):

        forecast_date = data.loc[
            forecast_index,
            "date",
        ]

        realised_loss = float(
            data.loc[
                forecast_index,
                "realised_10d_loss_bp",
            ]
        )

        # Include information available
        # on the forecast date.
        window_start = (
            forecast_index
            - window_size
            + 1
        )

        estimation_window = (
            data[
                "spread_change_bp"
            ]
            .iloc[
                window_start:
                forecast_index + 1
            ]
            .astype(float)
            .reset_index(drop=True)
        )

        estimation_window.name = (
            "spread_change_bp"
        )

        try:

            # AR(3)-GARCH(1,1)
            # Student-t model
            model = arch_model(
                estimation_window,
                mean="AR",
                lags=3,
                vol="GARCH",
                p=1,
                q=1,
                dist="t",
                rescale=False,
            )

            with warnings.catch_warnings():

                warnings.simplefilter(
                    "ignore"
                )

                try:

                    fitted_result = (
                        model.fit(
                            disp="off",
                            show_warning=False,
                        )
                    )

                except TypeError:

                    # Compatibility with versions
                    # of arch that do not accept
                    # show_warning.
                    fitted_result = (
                        model.fit(
                            disp="off"
                        )
                    )

            convergence_flag = int(
                fitted_result.convergence_flag
            )

            parameters = (
                extract_ar3_garch_parameters(
                    fitted_result
                )
            )

            persistence = parameters[
                "persistence"
            ]

            # Reproduce the notebook's
            # date-specific seed.
            forecast_seed = (
                base_seed
                + forecast_index
            )

            simulated_losses = (
                simulate_fhs_paths(
                    fitted_result=(
                        fitted_result
                    ),
                    estimation_window=(
                        estimation_window
                    ),
                    horizon=horizon,
                    n_simulations=(
                        n_simulations
                    ),
                    random_seed=(
                        forecast_seed
                    ),
                )
            )

            fhs_var = float(
                np.quantile(
                    simulated_losses,
                    confidence_level,
                )
            )

            exceedance = int(
                realised_loss
                > fhs_var
            )

            status = (
                "ok"
                if convergence_flag == 0
                else
                "convergence_warning"
            )

            records.append(
                {
                    "forecast_date":
                        forecast_date,

                    "fhs_var_99_bp":
                        fhs_var,

                    "realised_10d_loss_bp":
                        realised_loss,

                    "exceedance":
                        exceedance,

                    "persistence":
                        persistence,

                    "convergence_flag":
                        convergence_flag,

                    "status":
                        status,
                }
            )

        except Exception as error:

            records.append(
                {
                    "forecast_date":
                        forecast_date,

                    "fhs_var_99_bp":
                        np.nan,

                    "realised_10d_loss_bp":
                        realised_loss,

                    "exceedance":
                        np.nan,

                    "persistence":
                        np.nan,

                    "convergence_flag":
                        np.nan,

                    "status":
                        f"failed: {error}",
                }
            )

        if (
            forecast_number
            % progress_interval
            == 0
            or forecast_number
            == total_forecasts
        ):

            elapsed_minutes = (
                time.time()
                - start_time
            ) / 60

            print(
                f"Completed "
                f"{forecast_number}/"
                f"{total_forecasts} "
                f"forecasts in "
                f"{elapsed_minutes:.1f} "
                f"minutes"
            )

    return pd.DataFrame(
        records
    )