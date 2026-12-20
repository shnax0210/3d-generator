import subprocess
import sys
from pathlib import Path

scripts = sorted((Path(__file__).resolve().parents[1] / "scripts").rglob("*.py"))
assert scripts

for script in scripts:
    completed = subprocess.run([sys.executable, script, "--help"], capture_output=True, text=True)
    assert completed.returncode == 0, f"{script}:\n{completed.stderr}"
    print(f"{script.name}: ok")

print("test_scripts: OK")
