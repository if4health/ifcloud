import json
import numpy as np
from biosppy.signals import ecg
from script_runner import run

class NDArrayEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        return json.JSONEncoder.default(self, obj)
    
def proccessCalcRPEAKS(data):
    results = []
    for signal in data:
        out = ecg.ecg(signal=signal['signal'], sampling_rate=360, show=False)
        heart_rate = out["rpeaks"].tolist()

        results.append(heart_rate)
    return results

def lambda_handler(event, context):
    return run(
        process_function=proccessCalcRPEAKS,
        payloads=event["data"],
        prepare_signals=True,
        min_derivations=1
    )
