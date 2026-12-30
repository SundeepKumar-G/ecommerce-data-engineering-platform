from pathlib import Path

folders = [
    "dags",
    "ingestion",
    "spark_jobs",
    "config",
    "sql/staging",
    "sql/dimensions",
    "sql/facts",
    "scripts",
    "tests",
    "docs",
    ".github/workflows"
]

for folder in folders:
    Path(folder).mkdir(parents=True, exist_ok=True)
    print(f"Created: {folder}")

print("\nProject structure created successfully!")