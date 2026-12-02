"""Skip artwork generation only when the validated plan owns no model art."""
import hashlib
import json

CONTRACT='empty_model_registry_static_v1'
EMPTY_SOURCE='export const regions = {};\n'


def validate_config(config):
    flag=config.get('leaf_empty_registry_contract')
    if flag not in (None,CONTRACT):raise ValueError('UNKNOWN_LEAF_EMPTY_REGISTRY_CONTRACT')
    if flag and config.get('execution_codegen')!='leaf_scaffold_v1':raise ValueError('EMPTY_REGISTRY_REQUIRES_LEAF_SCAFFOLD')
    return flag


def route(plan,contract):
    if contract not in (None,CONTRACT):raise ValueError('UNKNOWN_LEAF_EMPTY_REGISTRY_CONTRACT')
    if plan.get('schema')!='leaf-execution-v1':raise ValueError('EMPTY_REGISTRY_REQUIRES_VALIDATED_LEAF_PLAN')
    keys=[leaf['key'] for leaf in plan['leaves'] if leaf['render_mode']=='model']
    static=contract==CONTRACT and not keys
    proof={'schema':CONTRACT,'contract':contract,'route':'static_empty_registry' if static else 'model_art_registry',
        'required_model_keys':keys,'dsl_leaf_count':len(plan['leaves']),
        'plan_sha256':hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False,
            separators=(',',':'),allow_nan=False).encode()).hexdigest(),
        'policy':'No model request when validated DSL already completely specifies every leaf. Compile unchanged geometry/literals/styles/paint with an exact empty registry. Any model-owned art retains the original model route and strict registry. No deletion, raster reuse, dropped art or validator relaxation.'}
    return EMPTY_SOURCE if static else None,proof
