import numpy as np
import pandas as pd
import pywt
import statistics
from ai_edge_litert.interpreter import Interpreter
from script_runner import run
import os
import boto3
from errors.processing.processing_error import ProcessingError
import json

def _make_lambda_client():
    endpoint = os.environ.get("LAMBDA_ENDPOINT")
    if endpoint:  # desenvolvimento (SAM local)
        return boto3.client(
            "lambda",
            region_name="us-east-1",
            endpoint_url=endpoint,
            aws_access_key_id="dummy",
            aws_secret_access_key="dummy",
        )
    return boto3.client("lambda")  # produção: região vem do ambiente da Lambda


_lambda_client = boto3.client(
    "lambda",
    region_name="us-east-1",
    endpoint_url="http://172.17.0.1:3001",
    aws_access_key_id="dummy",
    aws_secret_access_key="dummy",
)

RPEAKS_FUNCTION_NAME = "CalcRPEAKSLambda"


def get_rpeaks(mlii_payloads):
    """Chama a calcRPEAKS com os payloads MLII originais.
    Retorna uma lista de listas de picos R, uma por payload."""
    response = _lambda_client.invoke(
        FunctionName=RPEAKS_FUNCTION_NAME,
        InvocationType="RequestResponse",
        Payload=json.dumps({"data": mlii_payloads}),
    )
    result = json.loads(response["Payload"].read())

    if "errorType" in result:
        raise ProcessingError(
            f"calcRPEAKS crashed: {result.get('errorMessage')}"
        )
    if not result.get("success"):
        raise ProcessingError(f"calcRPEAKS failed: {result.get('body')}")

    return json.loads(result["body"])


def band_filter(signal):
    sig = signal.copy()

    for index in range(len(signal)):
        sig[index] = signal[index]

        if index >= 1:
            sig[index] += 2 * sig[index - 1]

        if index >= 2:
            sig[index] -= sig[index - 2]

        if index >= 6:
            sig[index] -= 2 * signal[index - 6]

        if index >= 12:
            sig[index] += signal[index - 12]

    result = sig.copy()

    for index in range(len(signal)):
        result[index] = -1 * sig[index]

        if index >= 1:
            result[index] -= result[index - 1]

        if index >= 16:
            result[index] += 32 * sig[index - 16]

        if index >= 32:
            result[index] += sig[index - 32]

    for index in range(len(signal)):
        if index >= 1:
            result[index] = (
                result[index] - result[index - 1] + 0.995 * result[index - 1]
            )
        else:
            result[index] = 0

    max_val = max(max(result), -min(result))
    if max_val != 0:
        result = [val / max_val for val in result]

    return result


def carac_temp(df):
    vet_pre = []
    vet_post = []
    vet_loc = []

    for index in range(len(df)):
        if index > 0:
            vet_pre.append((df["R Peak"][index]) - (df["R Peak"][index - 1]))
        else:
            vet_pre.append(0)

        if index < len(df) - 1:
            vet_post.append((df["R Peak"][index + 1]) - (df["R Peak"][index]))
        else:
            vet_post.append(0)

    df["pre"] = vet_pre
    df["post"] = vet_post

    for index in range(len(df)):
        if (index >= 5) and (index < len(df) - 5):
            temp_sum = sum(vet_post[index - 5 + i] for i in range(10))
            vet_loc.append(temp_sum / 10)
        else:
            vet_loc.append(0)

    df["loc"] = vet_loc

    temp_sum = sum(df["post"][index] for index in range(len(df) - 1))
    df["glob"] = temp_sum / (len(df) - 1)

    return df


def carac_morf(df):
    coef_max = []
    coef_min = []
    coef_mean = []
    coef_stndr_dev = []

    for index in range(len(df)):
        vetor = df.loc[index].values[0:253]
        cA4, cD4, cD3, cD2, cD1 = pywt.wavedec(vetor, 'db2', level=4)
        coef = np.concatenate((cA4, cD4, cD3, cD2, cD1))

        coef_max.append(max(coef))
        coef_min.append(min(coef))
        coef_mean.append(statistics.mean(coef))
        coef_stndr_dev.append(statistics.stdev(coef))

    df['morf_max'] = coef_max
    df['morf_min'] = coef_min
    df['morf_mean'] = coef_mean
    df['morf_stdr_dev'] = coef_stndr_dev

    return df


def adeq_dts(DF_MLII, DF_V5):
    colunas = ["pre", "post", "loc", "glob"] + [str(i) for i in range(253)] + [
        "morf_max", "morf_min", "morf_mean", "morf_stdr_dev"
    ]

    DF_MLII.columns = [str(c) for c in DF_MLII.columns]
    DF_V5.columns = [str(c) for c in DF_V5.columns]

    DF_MLII = DF_MLII[colunas]
    DF_V5 = DF_V5[colunas]

    base_MLII = [DF_MLII.iloc[index].values for index in range(len(DF_MLII))]
    base_V5 = [DF_V5.iloc[index].values for index in range(len(DF_V5))]

    return base_MLII, base_V5


def tpSig_predc(predc):
    labels = ["F", "N", "Q", "S", "V"]
    carac_predic = []

    for index in range(len(predc)):
        temp_vet = predc[index].tolist()
        carac_predic.append(labels[temp_vet.index(max(temp_vet))])

    return carac_predic


def predict_tflite(base_MLII, base_V5):

    base_MLII = np.asarray(
        base_MLII,
        dtype=np.float32
    )

    base_V5 = np.asarray(
        base_V5,
        dtype=np.float32
    )

    # (N, 261) -> (N, 261, 1)
    base_MLII = np.expand_dims(
        base_MLII,
        axis=-1
    )

    base_V5 = np.expand_dims(
        base_V5,
        axis=-1
    )
    
    # MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "200_model_900.tflite")
    
    # interpreter = Interpreter(
    #         model_path=MODEL_PATH
    # )

    interpreter = Interpreter(
        model_path="/opt/python/200_model_900.tflite"
    )

    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()

    input_mlii = None
    input_v5 = None

    for detail in input_details:

        name = detail["name"].lower()

        if "mlii" in name:
            input_mlii = detail

        elif "v5" in name:
            input_v5 = detail

    if input_mlii is None or input_v5 is None:
        input_mlii = input_details[0]
        input_v5 = input_details[1]

    n_beats = base_MLII.shape[0]

    predictions = []

    # O modelo convertido exige batch fixo (1, 261, 1)
    # — inferência por batimento
    for i in range(n_beats):

        beat_mlii = base_MLII[i:i + 1].astype(np.float32)
        beat_v5 = base_V5[i:i + 1].astype(np.float32)

        interpreter.set_tensor(
            input_mlii["index"],
            beat_mlii
        )

        interpreter.set_tensor(
            input_v5["index"],
            beat_v5
        )

        interpreter.invoke()

        output = interpreter.get_tensor(
            output_details[0]["index"]
        )

        predictions.append(output[0])

    return np.asarray(
        predictions,
        dtype=np.float32
    )

def inicio(data, rpeaks_list):
    results = []

    size_sig = 261

    for i in range(0, len(data), 2):

        # Cada execução usa duas derivações:
        # MLII e V5
        mlii = data[i]["signal"].tolist()
        v5 = data[i + 1]["signal"].tolist()

        pos = np.arange(len(mlii))

        r_peak = [int(p) for p in rpeaks_list[i // 2]]

        mlii_filter = band_filter(mlii)
        v5_filter = band_filter(v5)

        for index in range(len(r_peak) - 1, -1, -1):
            if r_peak[index] + 20 < len(v5_filter):
                r_peak[index] += 20
            else:
                r_peak.pop(index)

        min_length = min(
            len(mlii_filter),
            len(v5_filter),
            len(pos)
        )

        df = pd.DataFrame({
            "MLII": mlii_filter[:min_length],
            "V5": v5_filter[:min_length],
            "Temp": pos[:min_length]
        })

        pnts_ant = 90
        pnts_post = 162

        bat_mlii = []
        bat_v5 = []
        loc_r_peak = []

        for index in range(len(r_peak)):
            if (
                r_peak[index] - 1 - pnts_ant >= 0
                and
                r_peak[index] + pnts_post < len(df["MLII"])
            ):
                bat_mlii.append(
                    df["MLII"][
                        (r_peak[index] - 1 - pnts_ant):
                        (r_peak[index] + pnts_post)
                    ].values
                )

                bat_v5.append(
                    df["V5"][
                        (r_peak[index] - 1 - pnts_ant):
                        (r_peak[index] + pnts_post)
                    ].values
                )

                loc_r_peak.append(r_peak[index])

        df_mlii = pd.DataFrame(bat_mlii)
        df_v5 = pd.DataFrame(bat_v5)

        df_mlii["R Peak"] = loc_r_peak
        df_v5["R Peak"] = loc_r_peak

        df_mlii = carac_temp(df_mlii)
        df_v5 = carac_temp(df_v5)

        df_mlii = carac_morf(df_mlii)
        df_v5 = carac_morf(df_v5)

        base_MLII, base_V5 = adeq_dts(
            df_mlii,
            df_v5
        )

        predic = predict_tflite(
            base_MLII,
            base_V5
        )

        vetor_final_predic = tpSig_predc(predic)

        print(f"processed_data: {vetor_final_predic}")

        results.append(vetor_final_predic)

    return results

def lambda_handler(event, context):
    mlii_payloads = event["data"][0::2]

    def process(data):
        return inicio(data, get_rpeaks(mlii_payloads))

    return run(
        process_function=process,
        payloads=event["data"],
        prepare_signals=True,
        min_derivations=2
    )