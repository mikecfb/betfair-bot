
from Engines.forward_stability_validation_v19_1 import run
import json

if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
