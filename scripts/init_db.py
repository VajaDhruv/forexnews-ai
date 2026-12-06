"""Initialize database, seed historical/demo data, and run ML experiments across horizons."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.data.seed_historical import seed_database_if_empty  # noqa: E402
from app.db.database import SessionLocal, init_db  # noqa: E402
from app.ml.backtest import run_model_experiments_and_backtest  # noqa: E402


def main():
    init_db()
    db = SessionLocal()
    try:
        seeded = seed_database_if_empty(db)
        print(f"Database seeded: {seeded}")
        results = {}
        for h in ["1h", "4h"]:
            res = run_model_experiments_and_backtest(db, horizon=h, seed_audit_predictions=(h == "1h"))
            results[h] = res
            print(f"\n=== Horizon {h} ===")
            print("Samples:", res.get("samples"))
            print("Hybrid Filtered Test:", res.get("hybrid_filtered_test"))
        out_path = settings.ARTIFACTS_DIR / "experiment_results.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, default=str)
        print(f"\nSaved full experiment report to {out_path}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
