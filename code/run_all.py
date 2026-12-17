"""Rebuild everything from data/: answers/*.csv, output/*, monday_screen.html.

    python3 code/run_all.py            # full rebuild, then opens the Monday screen
    python3 code/run_all.py --no-open
"""
import os
import subprocess
import sys
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = ["fair_lines.py", "bet_value.py", "value_props_sgps.py", "bad_bets.py",
         "accounts.py", "quotes.py", "extras.py", "evidence.py", "monday_screen.py"]

for s in STEPS:
    print(f"== {s}", flush=True)
    args = [sys.executable, "-W", "ignore", os.path.join(HERE, s)]
    if s == "monday_screen.py" and "--no-open" in sys.argv:
        args.append("--no-open")
    subprocess.run(args, cwd=HERE, check=True, stdout=subprocess.DEVNULL if s not in ("monday_screen.py",) else None)
print("done: answers/ and monday_screen.html rebuilt")
