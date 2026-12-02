"""Immutable accepted groups and cumulative repair accounting for continuation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from .grouping import sha,pixel_sha
from .io_utils import read_json


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
        allow_nan=False,separators=(',',':')).encode()).hexdigest()


def checkpoint_binding(pipeline,sample,data):
    from .validation_freeze import implementation_hashes
    cfg=pipeline.config
    fields=('local_coordinate_frame','local_coordinate_contract','local_prompt_contract',
        'local_structure','local_repair_mode','source_content_contract','local_object_contract',
        'local_property_issue_contract','inventory_validation_mode','semantic_type_normalization',
        'source_layout_evidence','source_completeness_contract','source_inventory_gate_contract',
        'local_response_boundary_contract','local_chart_completion_contract','local_chart_leaf_limit',
        'local_evidence_geometry_contract','local_skeleton_schema_contract','source_control_occurrence_contract',
        'source_span_phase_contract','local_component_geometry_contract')
    model=cfg.get('model',{})
    binding={'source_pixels':pixel_sha(sample.screenshot),'detectors':sha(sample.uied_json),
        'native_pixels':pixel_sha(sample.native_screenshot) if sample.native_screenshot else None,
        'grouping':data,'implementation':implementation_hashes(pipeline.root),
        'method':{k:cfg.get(k) for k in fields},
        'model':{k:model.get(k) for k in ('name','provider','reasoning_effort','thinking',
            'max_output_tokens','max_retries','stream')},
        'source_bindings':getattr(getattr(pipeline,'source_evidence',None),'bindings',{})}
    if cfg.get('source_control_role_contract') is not None:
        binding['method']['source_control_role_contract']=cfg['source_control_role_contract']
    if cfg.get('source_occurrence_identity_contract') is not None:
        binding['method']['source_occurrence_identity_contract']=cfg['source_occurrence_identity_contract']
    if cfg.get('source_occurrence_identity_contract') == 'source_independent_repeat_veto_v1':
        # Research helpers are outside the generic src/prompts/scripts freeze.
        # Bind the actual new dispatch path before accepting/resuming a group.
        paths = ('source_repeat_identity_guard.py', 'source_ocr_grounding.py',
                 'source_layer_ownership.py', 'source_text_coverage.py',
                 'source_text_geometry_repair.py', 'source_pixel_text_geometry.py',
                 'source_execution_prototypes/source_span_geometry.py', 'source_pipeline_v6.py')
        binding['source_repeat_veto_implementation'] = {
            'research/'+p: sha(Path(pipeline.root)/'research'/p) for p in paths}
    if cfg.get('source_repair_visibility_contract') is not None:
        binding['method']['source_repair_visibility_contract']=cfg['source_repair_visibility_contract']
    if cfg.get('local_box_skeleton_contract') is not None:
        binding['method']['local_box_skeleton_contract']=cfg['local_box_skeleton_contract']
    if cfg.get('leaf_paint_contract') is not None:
        binding['method']['leaf_paint_contract']=cfg['leaf_paint_contract']
    if cfg.get('local_chart_request_path_contract') is not None:
        binding['method']['local_chart_request_path_contract']=cfg['local_chart_request_path_contract']
    if cfg.get('local_inner_text_box_contract') is not None:
        binding['method']['local_inner_text_box_contract']=cfg['local_inner_text_box_contract']
    if cfg.get('source_explicit_label_owner_contract') is not None:
        binding['method']['source_explicit_label_owner_contract']=cfg['source_explicit_label_owner_contract']
    if cfg.get('source_empty_chart_surface_contract') is not None:
        binding['method']['source_empty_chart_surface_contract']=cfg['source_empty_chart_surface_contract']
    if cfg.get('local_source_repair_routing_contract') is not None:
        binding['method']['local_source_repair_routing_contract']=cfg['local_source_repair_routing_contract']
    if cfg.get('local_chart_response_contract') is not None:
        binding['method']['local_chart_response_contract']=cfg['local_chart_response_contract']
    if cfg.get('source_surface_follow_contract') is not None:
        binding['method']['source_surface_follow_contract']=cfg['source_surface_follow_contract']
    if cfg.get('source_region_evidence_contract') is not None:
        binding['method']['source_region_evidence_contract']=cfg['source_region_evidence_contract']
    if cfg.get('source_chromatic_extent_contract') is not None:
        binding['method']['source_chromatic_extent_contract']=cfg['source_chromatic_extent_contract']
    if cfg.get('source_duplicate_dependency_contract') is not None:
        binding['method']['source_duplicate_dependency_contract']=cfg['source_duplicate_dependency_contract']
    if cfg.get('leaf_empty_registry_contract') is not None:
        binding['method']['leaf_empty_registry_contract']=cfg['leaf_empty_registry_contract']
    if cfg.get('source_underlay_geometry_contract') is not None:
        binding['method']['source_underlay_geometry_contract']=cfg['source_underlay_geometry_contract']
    if cfg.get('source_text_frame_guard_contract') is not None:
        binding['method']['source_text_frame_guard_contract']=cfg['source_text_frame_guard_contract']
    path=cfg.get('supplemental_source_ocr_path')
    if path:binding['supplemental_ocr']=sha(path)
    return binding


class GroupCheckpoints:
    def __init__(self,directory,binding,repair_limit,source=None):
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=False)
        self.signature=digest(binding);self.records={};self.used=0;self.source=None
        if source:
            self.source=Path(source);manifest=read_json(self.source/'manifest.json')
            if manifest.get('schema')!='group-checkpoints-v1' or manifest.get('binding_sha256')!=self.signature:
                raise ValueError('GROUP_CHECKPOINT_BINDING_MISMATCH')
            self.records=deepcopy(manifest['accepted']);self.used=manifest['repairs_consumed']
        if type(self.used) is not int or self.used<0 or type(repair_limit) is not int or repair_limit<self.used:
            raise ValueError('GROUP_CHECKPOINT_REPAIR_LIMIT')
        self.limit=repair_limit;self.current={}
        self.binding=binding;self.save()

    def atomic(self,path,value):
        temporary=path.with_suffix('.tmp')
        temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
        temporary.replace(path)

    def save(self):
        self.atomic(self.directory/'manifest.json',{'schema':'group-checkpoints-v1',
            'binding_sha256':self.signature,'binding':self.binding,
            'repair_limit':self.limit,'repairs_consumed':self.used,'accepted':self.current,
            'resumed_from':str(self.source) if self.source else None})

    def consume_repair(self):
        if self.used>=self.limit:raise ValueError('GROUP_CHECKPOINT_REPAIR_LIMIT')
        self.used+=1;self.save()

    def load(self,group_id,prompt):
        record=self.records.get(group_id)
        if record is None:return None
        if record['prompt_sha256']!=hashlib.sha256(prompt.encode()).hexdigest():
            raise ValueError('GROUP_CHECKPOINT_PROMPT_DRIFT')
        if record['file']!=hashlib.sha256(group_id.encode()).hexdigest()+'.json':
            raise ValueError('GROUP_CHECKPOINT_FILE_ID')
        path=self.source/record['file']
        if sha(path)!=record['sha256']:raise ValueError('GROUP_CHECKPOINT_CONTENT_DRIFT')
        value=read_json(path)
        if value['group_id']!=group_id:raise ValueError('GROUP_CHECKPOINT_GROUP_MISMATCH')
        return value

    def accept(self,group_id,children,audit,prompt,provenance=None):
        name=hashlib.sha256(group_id.encode()).hexdigest()+'.json'
        path=self.directory/name
        if path.exists():raise ValueError('GROUP_CHECKPOINT_ALREADY_ACCEPTED')
        value={'group_id':group_id,'children':children,'audit':audit,'provenance':provenance}
        self.atomic(path,value)
        self.current[group_id]={'file':name,'sha256':sha(path),
            'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()}
        self.save()
