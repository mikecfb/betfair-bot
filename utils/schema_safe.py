from pathlib import Path
import pandas as pd


ROOT = Path(__file__).resolve().parent


def safe_read_csv(path, required_columns=None):
    path = Path(path)

    if not path.exists():
        return pd.DataFrame()

    try:
        df = pd.read_csv(path)
    except Exception:
        return pd.DataFrame()

    required_columns = required_columns or []

    for col in required_columns:
        if col not in df.columns:
            df[col] = None

    return df


def ensure_columns(df, columns, default=None):
    for col in columns:
        if col not in df.columns:
            df[col] = default
    return df


def safe_numeric(df, column, default=0.0):
    if column not in df.columns:
        df[column] = default

    df[column] = pd.to_numeric(
        df[column],
        errors="coerce"
    ).fillna(default)

    return df


def safe_datetime(df, column):
    if column not in df.columns:
        df[column] = None

    df[column] = pd.to_datetime(
        df[column],
        errors="coerce",
        utc=True
    )

    return df
