from fhir.fhir_value_accessor import get_accessor


def apply_processed_values(
    components_to_change,
    request_components,
    processed_data
):
    """
    Writes the processed values back into the FHIR components.

    The number of returned components matches the number of
    results returned by the processing Lambda.
    """
    updated_components = []

    for i, raw_value in enumerate(processed_data):
        field = request_components[i]["changeField"]

        if isinstance(raw_value, list):
            normalized_value = " ".join(map(str, raw_value))
        elif raw_value is not None:
            normalized_value = (
                str(raw_value)
                .replace("\r\n", "")
                .replace("\n", "")
                .replace("\r", "")
            )
        else:
            normalized_value = None

        component = components_to_change[i]
        accessor = get_accessor(component)
        accessor["set"](component, field, normalized_value)
        updated_components.append(component)
    return updated_components