"""Reading, validating and importing the labelled cartel dataset.

Used by the `import_data` command and by the administrator's upload page (POST /api/admin/import/).
"""
import pandas as pd
from django.db import transaction

from core.models import Buyer, Contract, Supplier

# Columns that must be read as text (otherwise pandas may turn IDs into floats like "123.0")
TEXT_COLUMNS = ["persistent_id", "tender_id", "lot_id", "country", "buyer_id", "bidder_id", "cpv2_smp", "cartel_id"]

# Numeric risk screens kept in Contract.screens (ML features).
# Deliberately NOT included: is_cartel (target), cartel_id / cartel_tender (case identifiers),
# tender_year (stored as its own column) and raw IDs.
SCREEN_COLUMNS = [
    "lot_bidscount", "lot_bidscount_avg", "lot_bidscount_avg_lag",
    "singleb_avg", "singleb_avg_lag",
    "bid_isconsortium", "bid_issubcontracted", "bid_issubcontracted_avg", "bid_issubcontracted_avg_lag",
    "relative_value", "relative_value_avg", "relative_value_avg_lag",
    "cpv3_avg_bidder_yearly", "cpv3_avg_bidder_yearly_avg_lag",
    "buyer_avg_bidder_yearly", "buyer_avg_bidder_yearly_avg_lag",
    "contract_count_bidder_yearly",
    "MAD_buyer", "benfords_buyer_yearly_avg", "benfords_buyer_yearly_avg_lag",
    "MAD_market", "benfords_market_yearly_avg", "benfords_market_yearly_avg_lag",
]

REQUIRED_COLUMNS = (
    ["persistent_id", "tender_id", "lot_id", "country", "tender_year", "buyer_id", "bidder_id",
     "is_cartel", "cpv2_smp", "cartel_id"] + SCREEN_COLUMNS
)


class DatasetError(ValueError):
    """The file cannot be imported (unreadable, wrong columns, invalid values...)."""
    code = "invalid_dataset"


class ContractsExist(DatasetError):
    """Importing again would duplicate the contracts (the data has no natural key)."""
    code = "contracts_exist"


class ReviewedCasesExist(DatasetError):
    """Replacing the data would delete decisions that analysts already took."""
    code = "reviewed_cases_exist"


def clean(value):
    """NaN -> None (JSON and nullable DB columns cannot store NaN)."""
    return None if pd.isna(value) else value


def read_dataset(source) -> pd.DataFrame:
    """A CSV path or file-like object -> validated DataFrame. Raises DatasetError, never touches the database."""
    try:
        df = pd.read_csv(source, dtype={c: str for c in TEXT_COLUMNS}, low_memory=False)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, ValueError) as exc:
        raise DatasetError(f"The file could not be read as a CSV ({exc.__class__.__name__}).") from exc
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise DatasetError(f"The CSV is missing expected columns: {missing}")
    if df.empty:
        raise DatasetError("The CSV contains no rows.")
    return df


def validated_rows(df):
    keys = ["tender_id", "bidder_id", "country", "tender_year", "is_cartel", "cartel_id"]
    data = df.copy()
    for col in ["cartel_id", "bidder_id", "country", "tender_id"]:
        data[col] = data[col].astype("string").str.strip().replace("", pd.NA)
    data = data.dropna(subset=keys).copy()
    if data.empty:
        raise DatasetError("No usable rows. Existing data was preserved.")
    for col in ["is_cartel", "tender_year", *SCREEN_COLUMNS]:
        values = pd.to_numeric(data[col], errors="coerce")
        bad = (values.isna() & data[col].notna()) | values.isin([float("inf"), -float("inf")])
        if col == "is_cartel":
            bad |= ~values.isin([0, 1])
        if col == "tender_year":
            bad |= ~values.between(1000, 9999) | (values % 1 != 0)
        if bad.any():
            raise DatasetError(f"Invalid {col} at CSV row {data.index[bad][0] + 2}.")
        data[col] = values
    return data


@transaction.atomic
def import_dataframe(df, clear=False, force=False, batch_size=1000, digest="", actor="CLI") -> dict:
    """Store the contracts (plus suppliers and buyers). All or nothing: a failure leaves the database untouched.

    clear=True first deletes the existing contracts, suppliers, buyers and everything derived from them
    (predictions, clusters, cases). It refuses if analysts already reviewed cases, unless force=True.
    """
    from cases.models import FlaggedCase            # local imports: results of the other modules
    from graph_analysis.models import Cluster

    from django.db import connection
    from .models import ImportRun, Pipeline
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(741872)")
    if Pipeline.objects.filter(active=True).exists():
        raise DatasetError("Processing is still running.")
    if Contract.objects.exists() and not clear:
        raise ContractsExist("The database already has contracts. Importing again would duplicate them: replace the data instead.")
    if clear and not force and FlaggedCase.protected_cases().exists():
        raise ReviewedCasesExist("Analysts already reviewed cases. Replacing the data would delete their decisions.")

    n_read = len(df)
    df = validated_rows(df)
    n_skipped = n_read - len(df)

    with transaction.atomic():
        if clear:
            Cluster.objects.all().delete()       # also deletes the cluster cases
            Contract.objects.all().delete()      # also deletes predictions and contract cases
            Supplier.objects.all().delete()
            Buyer.objects.all().delete()

        Supplier.objects.bulk_create([Supplier(bidder_id=b) for b in df["bidder_id"].unique()], ignore_conflicts=True)
        Buyer.objects.bulk_create([Buyer(buyer_id=b) for b in df["buyer_id"].dropna().unique()], ignore_conflicts=True)
        supplier_pk = dict(Supplier.objects.values_list("bidder_id", "id"))
        buyer_pk = dict(Buyer.objects.values_list("buyer_id", "id"))

        contracts = []
        try:
            for row in df.to_dict("records"):
                screens = {c: clean(row[c]) for c in SCREEN_COLUMNS}
                buyer_key = clean(row["buyer_id"])
                contracts.append(Contract(
                    tender_id=row["tender_id"],
                    lot_id=clean(row["lot_id"]),
                    persistent_id=clean(row["persistent_id"]),
                    country=row["country"],
                    tender_year=int(row["tender_year"]),
                    buyer_id=buyer_pk[buyer_key] if buyer_key is not None else None,   # FK column (our pk)
                    supplier_id=supplier_pk[row["bidder_id"]],                          # FK column (our pk)
                    cpv2=clean(row["cpv2_smp"]) or "",
                    lot_bids_count=screens["lot_bidscount"],
                    relative_value=screens["relative_value"],
                    screens=screens,
                    is_cartel=bool(int(row["is_cartel"])),
                    cartel_id=row["cartel_id"],
                ))
        except (ValueError, TypeError) as exc:
            raise DatasetError("Some rows contain invalid values (for example a non-numeric year or label).") from exc
        Contract.objects.bulk_create(contracts, batch_size=batch_size)

    ImportRun.objects.create(rows=len(df), skipped=n_skipped, digest=digest, actor=actor)
    n_no_buyer = sum(1 for c in contracts if c.buyer_id is None)
    n_pos = sum(1 for c in contracts if c.is_cartel)
    return {
        "rows_read": n_read, "rows_skipped": n_skipped, "contracts": len(contracts),
        "suppliers": Supplier.objects.count(), "buyers": Buyer.objects.count(),
        "without_buyer": n_no_buyer, "positive_share": n_pos / len(contracts) if contracts else 0.0,
    }