import re
import time
import warnings

import numpy as np
import pandas as pd

from arch import arch_model


# ---------------------------------------------------------
# 1. Prepare modelling data
# ---------------------------------------------------------

def prepare_parametric_model_data(data):
    """
    Prepare funding-spread data for rolling
    parametric GARCH VaR modelling.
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
        .dropna(subset=["spread_change_bp"])
        .sort_values("date")
        .reset_index(drop=True)
    )

    return model_data


# ---------------------------------------------------------
# 2. Extract fitted parameters
# ---------------------------------------------------------

def extract_garch_t_parameters(fitted_result):
    """
    Extract AR(3), GARCH(1,1), and Student-t
    parameters from a fitted arch model.
    """

    params = fitted_result.params

    if "Const" in params.index:
        constant = float(params["Const"])
    elif "mu" in params.index:
        constant = float(params["mu"])
    else:
        constant = 0.0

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
            "AR coefficients."
        )

    ar_coefficients = np.array(
        [
            value
            for _, value in ar_parameters
        ],
        dtype=float,
    )

    return {
        "constant": constant,
        "ar_coefficients": ar_coefficients,
        "omega": float(params["omega"]),
        "alpha": float(params["alpha[1]"]),
        "beta": float(params["beta[1]"]),
        "nu": float(params["nu"]),
    }


# ---------------------------------------------------------
# 3. Simulate parametric GARCH-t paths
# ---------------------------------------------------------

def simulate_parametric_garch_paths(
    fitted_result,
    estimation_window,
    horizon,
    n_simulations,
    random_seed,
):
    """
    Simulate future spread changes using the fitted
    AR(3)-GARCH(1,1) model and parametric Student-t
    innovations.
    """

    parameters = extract_garch_t_parameters(
        fitted_result
    )

    constant = parameters["constant"]
    ar_coefficients = parameters["ar_coefficients"]
    omega = parameters["omega"]
    alpha = parameters["alpha"]
    beta = parameters["beta"]
    nu = parameters["nu"]

    if nu <= 2:
        raise ValueError(
            "Student-t degrees of freedom must "
            "be greater than 2."
        )

    rng = np.random.default_rng(
        random_seed
    )

    # Draw Student-t shocks.
    raw_shocks = rng.standard_t(
        df=nu,
        size=(
            n_simulations,
            horizon,
        ),
    )

    # Standardise Student-t shocks so variance = 1.
    simulated_shocks = (
        raw_shocks
        * np.sqrt(
            (nu - 2) / nu
        )
    )

    simulated_changes = np.empty(
        (
            n_simulations,
            horizon,
        ),
        dtype=float,
    )

    history = np.asarray(
        estimation_window,
        dtype=float,
    )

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
            volatility_series.iloc[-1] ** 2
        ),
    )

    for step in range(horizon):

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

        current_mean = (
            constant
            + lag_values
            @ ar_coefficients
        )

        current_residual = (
            np.sqrt(current_variance)
            * simulated_shocks[:, step]
        )

        current_change = (
            current_mean
            + current_residual
        )

        simulated_changes[
            :,
            step,
        ] = current_change

        lag_values[:, 2] = (
            lag_values[:, 1]
        )

        lag_values[:, 1] = (
            lag_values[:, 0]
        )

        lag_values[:, 0] = (
            current_change
        )

        previous_residual = (
            current_residual
        )

        previous_variance = (
            current_variance
        )

    return simulated_changes.sum(
        axis=1
    )


# ---------------------------------------------------------
# 4. Rolling parametric GARCH-t VaR
# ---------------------------------------------------------

def run_rolling_parametric_garch(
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
    Produce rolling parametric AR(3)-GARCH(1,1)-t
    VaR forecasts.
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

    for forecast_number, forecast_index in enumerate(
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

        window_start = (
            forecast_index
            - window_size
            + 1
        )

        estimation_window = (
            data["spread_change_bp"]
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
                    fitted_result = model.fit(
                        disp="off",
                        show_warning=False,
                    )

                except TypeError:
                    fitted_result = model.fit(
                        disp="off"
                    )

            convergence_flag = int(
                fitted_result.convergence_flag
            )

            forecast_seed = (
                base_seed
                + forecast_index
            )

            simulated_losses = (
                simulate_parametric_garch_paths(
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

            var_bp = float(
                np.quantile(
                    simulated_losses,
                    confidence_level,
                )
            )

            exceedance = int(
                realised_loss > var_bp
            )

            records.append(
                {
                    "forecast_date":
                        forecast_date,

                    "var_bp":
                        var_bp,

                    "realised_loss_bp":
                        realised_loss,

                    "exceedance":
                        exceedance,

                    "convergence_flag":
                        convergence_flag,

                    "status":
                        (
                            "ok"
                            if convergence_flag == 0
                            else
                            "convergence_warning"
                        ),
                }
            )

        except Exception as error:

            records.append(
                {
                    "forecast_date":
                        forecast_date,

                    "var_bp":
                        np.nan,

                    "realised_loss_bp":
                        realised_loss,

                    "exceedance":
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
                f"in "
                f"{elapsed_minutes:.1f} "
                f"minutes"
            )

    return pd.DataFrame(
        records
    )