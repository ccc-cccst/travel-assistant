import json
from pathlib import Path
from chinatravel.symbol_verification.commonsense_constraint import Is_transport_correct
root=Path("artifacts/data")
x=json.loads((root/"nov16-smoke/x11e030.json").read_text(encoding="utf8"))
q=json.loads((root/"5e0ee8a/query_sets/xian11/easy/x11e030.json").read_text(encoding="utf8"))
print(Is_transport_correct(q,x["plan"])[1])
