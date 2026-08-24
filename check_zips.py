import zipfile
from pathlib import Path

agg_dir = Path(r"C:\Users\Sandeep\Documents\Trading project\SOLUSDT\aggTrades")
for fp in sorted(agg_dir.glob("*.zip")):
    try:
        with zipfile.ZipFile(fp) as zf:
            zf.testzip()
        print(f"[OK]   {fp.name} ({fp.stat().st_size / 1024 / 1024:.1f} MB)")
    except Exception as e:
        print(f"[BAD]  {fp.name} - {e}")
