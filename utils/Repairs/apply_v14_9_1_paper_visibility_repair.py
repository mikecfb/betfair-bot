
from pathlib import Path
import re
import py_compile

ROOT = Path(__file__).resolve().parent
target = ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py"

print("v14.9.1 paper visibility repair starting...")

if not target.exists():
    raise FileNotFoundError(f"Cannot find {target}")

text = target.read_text(encoding="utf-8")

backup = target.with_suffix(".py.pre_v14_9_1_repair")
if not backup.exists():
    backup.write_text(text, encoding="utf-8")
    print(f"Backup created: {backup.name}")

old = 'out["strategy"] = df.get("strategy", df.get("simulated_strategy", df.get("decision", "SIMULATED"))).astype(str)'

new = '''strategy_source = df.get("strategy")
    if strategy_source is None:
        strategy_source = df.get("simulated_strategy")
    if strategy_source is None:
        strategy_source = df.get("decision")
    if strategy_source is None:
        out["strategy"] = "SIMULATED"
    else:
        out["strategy"] = strategy_source.astype(str)'''

if old in text:
    text = text.replace(old, new)
    print("Patched direct strategy fallback line.")
else:
    pattern = r'(?m)^(\s*)out\["strategy"\]\s*=\s*df\.get\("strategy".*?\.astype\(str\)\s*$'
    m = re.search(pattern, text)
    if not m:
        print("Direct line not found. Checking whether file already contains v14.9.1 repair logic...")
        if 'strategy_source = df.get("strategy")' not in text:
            raise RuntimeError("Could not locate the strategy fallback line to patch. File may differ from expected v14.9 layout.")
    else:
        indent = m.group(1)
        replacement = (
            indent + 'strategy_source = df.get("strategy")\n'
            + indent + 'if strategy_source is None:\n'
            + indent + '    strategy_source = df.get("simulated_strategy")\n'
            + indent + 'if strategy_source is None:\n'
            + indent + '    strategy_source = df.get("decision")\n'
            + indent + 'if strategy_source is None:\n'
            + indent + '    out["strategy"] = "SIMULATED"\n'
            + indent + 'else:\n'
            + indent + '    out["strategy"] = strategy_source.astype(str)'
        )
        text = re.sub(pattern, replacement, text)
        print("Patched strategy fallback line using flexible matcher.")

target.write_text(text, encoding="utf-8")

print("Checking syntax...")
py_compile.compile(str(target), doraise=True)
print("OK syntax:", target)

print("v14.9.1 repair complete.")
