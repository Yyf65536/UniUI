from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
from copy import deepcopy
import hashlib
import math
from pathlib import Path
import shutil
from typing import Any

from .canvas import Canvas, scale_detection_coordinates
from .dsl import attach_children_by_id, extract_code_from_markdown, extract_json_from_markdown, find_nodes_with_empty_children
from .io_utils import encode_image, read_json, safe_sample_id, stringify_json, write_json, write_text
from .llm import RetryConfig, build_client, with_retries
from .messages import one_image_message, text_message, two_image_message
from .prompt_loader import PromptLoader
from .renderers.subprocess_renderer import CommandRenderer


@dataclass(frozen=True)
class Sample:
    sample_id: str
    screenshot: Path
    grouping_json: Path
    grouping_image: Path
    uied_json: Path
    uied_image: Path
    native_screenshot: Path | None = None


class UniUIPipeline:
    def __init__(self, config: dict[str, Any], root: Path) -> None:
        from .local_component_edits import validate_geometry_config
        validate_geometry_config(config)
        from .source_repair_routing import validate_routing_config
        validate_routing_config(config)
        from .chart_response_contract import validate_config as validate_chart_response_config
        validate_chart_response_config(config)
        from .source_surface_follow import validate_config as validate_surface_follow_config
        validate_surface_follow_config(config)
        from .source_region_evidence import validate_config as validate_region_config
        validate_region_config(config)
        from .source_chromatic_components import validate_config as validate_chromatic_config
        validate_chromatic_config(config)
        from .source_delegate_dependencies import validate_config as validate_dependency_config
        validate_dependency_config(config)
        if config.get('source_duplicate_dependency_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_DELEGATE_DEPENDENCY_REQUIRES_BOUND_SOURCE_PIPELINE')
        from .leaf_codegen_routing import validate_config as validate_empty_registry_config
        validate_empty_registry_config(config)
        from .source_underlay_geometry import validate_config as validate_underlay_config
        validate_underlay_config(config)
        from .source_control_roles import validate_config as validate_role_config
        validate_role_config(config)
        from .source_occurrence_identity import validate_config as validate_identity_config
        validate_identity_config(config)
        from .source_repair_visibility import validate_config as validate_visibility_config
        validate_visibility_config(config)
        from .source_box_skeleton import validate_config as validate_box_config
        validate_box_config(config)
        from .source_chart_request_path import validate_config as validate_chart_path_config
        validate_chart_path_config(config)
        from .source_inner_text_box import validate_config as validate_inner_box_config
        validate_inner_box_config(config)
        from .source_explicit_label_owner import validate_config as validate_label_owner_config
        validate_label_owner_config(config)
        from .source_empty_chart_surface import validate_config as validate_empty_surface_config
        validate_empty_surface_config(config)
        from .source_component_detail import validate_config as validate_component_detail_config
        validate_component_detail_config(config)
        from .leaf_paint_layers import validate_config as validate_paint_config
        validate_paint_config(config)
        if config.get('source_empty_chart_surface_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('EMPTY_CHART_SURFACE_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_component_detail_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('COMPONENT_DETAIL_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('local_inner_text_box_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('INNER_TEXT_BOX_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('local_chart_request_path_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('CHART_REQUEST_PATH_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('local_box_skeleton_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_BOX_SKELETON_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_repair_visibility_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_REPAIR_VISIBILITY_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_occurrence_identity_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_IDENTITY_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_control_role_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_CONTROL_ROLE_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_underlay_geometry_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_UNDERLAY_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_region_evidence_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SOURCE_REGION_REQUIRES_BOUND_SOURCE_PIPELINE')
        if config.get('source_surface_follow_contract') and not getattr(self,'source_evidence',None):
            raise ValueError('SURFACE_FOLLOW_REQUIRES_BOUND_SOURCE_PIPELINE')
        self.config = config
        self.root = root
        self.prompts = PromptLoader(root / config["paths"]["prompts_dir"])
        model_cfg = config["model"]
        self.client = build_client(
            model_cfg.get("provider", "auto"),
            model_cfg["name"],
            base_url=model_cfg.get("base_url"),
            api_key=model_cfg.get("api_key"),
        )
        self.retry = RetryConfig(max_retries=model_cfg.get("max_retries", 1))
        if model_cfg.get("reasoning_effort"):
            self.client.reasoning_effort = model_cfg["reasoning_effort"]
        for option in ('max_output_tokens', 'stream', 'request_timeout', 'stream_deadline'):
            if option in model_cfg:
                if model_cfg.get('provider') != 'openai_chat':
                    raise ValueError(f'{option} is currently supported by the explicit Chat adapter only')
                setattr(self.client, option, model_cfg[option])
        if model_cfg.get('thinking'):
            if model_cfg.get('provider') != 'openai_chat' or not model_cfg['name'].startswith('deepseek'):
                raise ValueError('Thinking toggle requires the verified DeepSeek Chat adapter')
            self.client.thinking = model_cfg['thinking']
        journal = model_cfg.get("request_journal")
        if journal:
            from .request_journal import JournalClient
            self.client = JournalClient(self.client, Path(journal), model_cfg["reserved_max_calls"])

    def run(self, sample: Sample, target: str) -> Path:
        work_dir = self.root / self.config["paths"]["work_dir"] / sample.sample_id
        if work_dir.exists() and any(work_dir.iterdir()):
            raise ValueError("OUTPUT_EXISTS: choose a fresh work_dir; historical runs must not be overwritten")
        work_dir.mkdir(parents=True, exist_ok=True)

        sample = self.prepare_canvas(sample, work_dir)

        if self.config.get("method_variant", "original") == "direct":
            code_path = self.generate_direct(sample, target, work_dir)
        else:
            dsl = self.synthesize_dsl(sample, work_dir)
            code_path = self.generate_code(sample, dsl, target, work_dir)

        render_cfg = self.config["render"]
        max_rounds = int(render_cfg.get("max_rounds", 0))
        command = render_cfg.get("commands", {}).get(target)
        if command:
            code_path = self.refine_with_rendering(sample, code_path, target, work_dir, command, max_rounds)

        return code_path

    def generate_direct(self, sample: Sample, target: str, work_dir: Path) -> Path:
        paths = {"react_native": "baselines/direct_react_native.md", "html": "baselines/direct_html.md"}
        if target not in paths:
            raise ValueError("A frozen Direct prompt is available only for RN and HTML")
        prompt = self.prompts.load(paths[target]) + self.canvas_prompt(sample)
        prompt += self.asset_prompt(sample)
        prompt += self.installed_codegen_prompt(target,work_dir)
        response = with_retries(self.client, self.codegen_reference_message(prompt, sample, work_dir),
                                json_format=False, retry=self.retry)
        write_text(work_dir/'codegen-response.txt', response)
        output = work_dir / f"initial.{self.extension_for_target(target)}"
        code = extract_code_from_markdown(response, self.language_for_target(target))
        code = self.normalize_codegen(code, target, work_dir)
        write_text(output, code)
        return output

    def normalize_codegen(self, code, target, work_dir, prefix='codegen'):
        if not self.config.get('engineering_normalization', False) or target != 'react_native':
            return code
        from .engineering_normalization import normalize_tsx
        write_text(work_dir/(prefix+'.raw.tsx'), code)
        result = normalize_tsx(code, self.root, include_symbols=self.config.get('engineering_symbols', False))
        write_json(work_dir/(prefix+'-normalization.json'), {
            'source_sha256':hashlib.sha256(code.encode()).hexdigest(),
            'result_sha256':hashlib.sha256(result['code'].encode()).hexdigest(),
            'edits':result['edits'],
            'scope':'Uniform opt-in syntax/type/glyph-name engineering normalization; no layout repair or method gain claim.'})
        return result['code']

    def installed_codegen_prompt(self,target,work_dir):
        if not self.config.get('installed_codegen_contract',False) or target!='react_native':
            return ''
        from .installed_codegen_contract import build_installed_codegen_contract
        contract=build_installed_codegen_contract(self.root/'renderers/expo-runner')
        expected=self.config.get('installed_codegen_contract_sha256')
        if expected and expected!=contract['audit']['contract_sha256']:
            raise ValueError('INSTALLED_CODEGEN_DEPENDENCIES_CHANGED')
        write_json(work_dir/'installed-codegen-contract.json',contract['audit'])
        write_text(work_dir/'installed-codegen-contract.txt',contract['prompt'])
        return '\n\n'+contract['prompt']

    def canvas_for(self, sample: Sample) -> Canvas:
        return Canvas.from_image(sample.screenshot, self.config["render"].get("width", 375))

    def canvas_prompt(self, sample: Sample) -> str:
        prompt = self.canvas_for(sample).prompt()
        if sample.native_screenshot:
            prompt = prompt.replace('All supplied images and detection coordinates are already in this target canvas.',
                'Detection coordinates and canonical images use this target canvas. A separately labelled native-detail image is for reading small content only, NOT another output canvas.')
        return prompt

    def reference_message(self, prompt: str, image: Path, sample: Sample):
        messages = one_image_message(prompt, encode_image(image))
        if sample.native_screenshot:
            messages[0]['content'].extend([
                {'text':'CLEAN NATIVE-DETAIL REFERENCE — same page before downsampling; read small text here, but ALL output coordinates remain on the stated canonical canvas.'},
                {'image':'data:image/png;base64,'+encode_image(sample.native_screenshot)}])
        return messages

    def codegen_reference_message(self, prompt: str, sample: Sample, work_dir: Path):
        # The bound source subclass may opt into codegen-only detail inputs.
        # Legacy/default message bytes and perception/repair inputs are unchanged.
        return self.reference_message(prompt, sample.screenshot, sample)

    def asset_prompt(self, sample: Sample) -> str:
        path = self.config.get("asset_catalog")
        if not path:
            return ""
        from .common_assets import load_catalog, catalog_prompt
        return catalog_prompt(load_catalog(path, sample.sample_id))

    def prepare_canvas(self, sample: Sample, work_dir: Path) -> Sample:
        canvas = self.canvas_for(sample)
        destination = work_dir / "canvas_inputs"
        changes: dict[str, Path] = {}
        sources: dict[str, Any] = {}
        sizes: dict[str, tuple[int, int]] = {}
        for field in ("screenshot", "grouping_image", "uied_image"):
            source = getattr(sample, field)
            output = destination / f"{field}.png"
            sizes[field] = canvas.prepare_image(source, output)
            changes[field] = output
            sources[field] = {"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "size": sizes[field]}
        for field, image_field in (("grouping_json", "grouping_image"), ("uied_json", "uied_image")):
            source = getattr(sample, field)
            output = destination / f"{field}.json"
            write_json(output, scale_detection_coordinates(read_json(source), sizes[image_field], canvas.size))
            changes[field] = output
            sources[field] = {"path": str(source.resolve()), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
        if self.config.get('perception_native_detail', False):
            from .fullpage_metrics import load_srgb
            from .grouping import check_native_reference
            source = sample.native_screenshot or sample.screenshot
            image, _ = load_srgb(source, assume_untagged_srgb=True)
            output = destination/'native_reference.png'
            image.save(output)
            check_native_reference(changes['screenshot'], output)
            changes['native_screenshot'] = output
            sources['native_screenshot'] = {'path':str(source.resolve()),'sha256':hashlib.sha256(source.read_bytes()).hexdigest(), 'size':list(image.size)}
        write_json(work_dir / "canvas.json", {"policy": "reference-aspect-srgb-v2", **asdict(canvas), "sources": sources,
                    "color_policy": "ICC_to_sRGB_before_resize; untagged_assumed_sRGB; alpha_on_white"})
        return replace(sample, **changes)

    def synthesize_dsl(self, sample: Sample, work_dir: Path) -> dict[str, Any]:
        mode = self.config.get('grouping_mode', 'legacy')
        if mode == 'grounded_v1':
            return self.synthesize_grounded_dsl(sample, work_dir)
        if mode != 'legacy':
            raise ValueError('Unknown grouping_mode')
        dsl_spec = self.prompts.load(self.config["prompts"]["dsl_spec"])
        grouping = stringify_json(read_json(sample.grouping_json))
        shallow_prompt = self.prompts.render(
            self.config["prompts"]["shallow_dsl"],
            dsl_spec=dsl_spec,
            grouping_json=grouping,
        )
        canvas = self.canvas_for(sample)
        shallow_prompt += self.canvas_prompt(sample)
        shallow_text = with_retries(
            self.client,
            self.reference_message(shallow_prompt, sample.grouping_image, sample),
            json_format=True,
            retry=self.retry,
        )
        dsl = extract_json_from_markdown(shallow_text)
        write_json(work_dir / "shallow_dsl.json", dsl)
        canvas.check_dsl(dsl)

        atomic_components = stringify_json(read_json(sample.uied_json))
        local_nodes = find_nodes_with_empty_children(dsl)
        if len(local_nodes) > self.config.get("max_local_groups", 1000):
            raise ValueError("LOCAL_GROUP_BUDGET: shallow DSL has more groups than the frozen pilot allows")
        for node in local_nodes:
            local_prompt = self.prompts.render(
                self.config["prompts"]["local_dsl"],
                dsl_spec=dsl_spec,
                parent_dsl=stringify_json(node),
                atomic_components=atomic_components,
            )
            local_prompt += self.canvas_prompt(sample)
            local_text = with_retries(
                self.client,
                self.reference_message(local_prompt, sample.uied_image, sample),
                # The local schema is a JSON array; Responses json_object
                # explicitly requires an object and conflicts with that schema.
                json_format=False,
                retry=self.retry,
            )
            children = extract_json_from_markdown(local_text)
            if not isinstance(children, list):
                raise ValueError("LOCAL_DSL_SCHEMA: expected children array")
            dsl = attach_children_by_id(dsl, str(node["id"]), children)

        write_json(work_dir / "unified_dsl.json", dsl)
        return dsl

    def prevalidate_local_children(self, children, parent, sample, canvas):
        """Optional source-bound extension; the default remains a strict no-op.

        It runs before the existing validators/model repair decision, not after
        a page is selected by its score. Subclasses must preserve the raw model
        response and return a separately auditable, source-bound derivation.
        """
        return children, None

    def prepare_local_source_evidence(self, evidence, parent, sample, canvas, directory):
        """Default no-op; a bound-source subclass may add source-only inputs."""
        if self.config.get('source_region_evidence_contract'):
            raise ValueError('SOURCE_REGION_REQUIRES_BOUND_SOURCE_PIPELINE')
        return evidence

    def prevalidate_local_source(self, children, parent, sample, canvas, evidence):
        """Evidence-aware extension; legacy subclasses keep their old hook."""
        if self.config.get('source_underlay_geometry_contract'):
            raise ValueError('SOURCE_UNDERLAY_REQUIRES_BOUND_SOURCE_PIPELINE')
        if self.config.get('source_surface_follow_contract'):
            raise ValueError('SURFACE_FOLLOW_REQUIRES_BOUND_SOURCE_PIPELINE')
        return self.prevalidate_local_children(children, parent, sample, canvas)

    def validate_local_source(self, children, parent, sample, canvas, evidence,
                              previous_audit=None):
        """Optional independently grounded content gate, using existing retries.

        The default is a no-op. Source audit state is scoped to this group and
        retained across its one repair, so erasing a challenged description
        need not erase an unresolved source conflict. No new call is allocated.
        """
        return [], None

    def bind_local_source_responsibility(self, children, parent, sample, canvas):
        """Default no-op; normalized RAW responsibility precedes source fitting."""
        if self.config.get('source_control_role_contract'):
            raise ValueError('SOURCE_CONTROL_ROLE_REQUIRES_BOUND_SOURCE_PIPELINE')
        return None

    def validate_local_source_with_responsibility(self, children, parent, sample, canvas,
                                                 evidence, previous_audit, binding):
        """Preserve existing subclass hooks when the new contract is absent."""
        if self.config.get('source_control_role_contract'):
            raise ValueError('SOURCE_CONTROL_ROLE_REQUIRES_BOUND_SOURCE_PIPELINE')
        return self.validate_local_source(children, parent, sample, canvas, evidence, previous_audit)

    def synthesize_grounded_dsl(self, sample: Sample, work_dir: Path) -> dict[str, Any]:
        from .grouping import (regenerate_grouping, load_accepted_grouping,
                               shallow_from_groups, local_evidence, validate_local,
                               namespace_children)
        canvas = self.canvas_for(sample)
        limit = int(self.config.get('max_local_groups', 8))
        supplemental_atoms = None
        supplemental_path = self.config.get('supplemental_source_ocr_path')
        if supplemental_path:
            from .supplemental_source_ocr import source_atoms
            if not sample.native_screenshot:
                raise ValueError('SUPPLEMENTAL_OCR_REQUIRES_NATIVE_SOURCE')
            supplemental_atoms, provenance = source_atoms(
                read_json(Path(supplemental_path)), sample.native_screenshot, canvas.size)
            provenance['cache_sha256'] = hashlib.sha256(Path(supplemental_path).read_bytes()).hexdigest()
            write_json(work_dir/'supplemental-source-provenance.json', provenance)
        output = work_dir / 'grouping'
        reused = self.config.get('accepted_grouping_dir')
        if reused:
            data, atoms = load_accepted_grouping(reused, sample, canvas, limit)
            # Validate before copying and never replace an earlier run.
            shutil.copytree(reused, output)
            write_json(work_dir / 'grouping-reuse.json', {'source': str(Path(reused).resolve()),
                       'policy': 'same-canvas-pixels-and-detectors-and-accepted-file-hash'})
        else:
            data, atoms = regenerate_grouping(sample, canvas, self.client, self.retry,
                                              self.prompts, output, limit, native_reference=sample.native_screenshot)
        dsl = shallow_from_groups(data)
        write_json(work_dir / 'shallow_dsl.json', dsl)
        canvas.check_dsl(dsl)
        spec = self.prompts.load(self.config['prompts']['dsl_spec'])
        coordinate_frame = self.config.get('local_coordinate_frame', 'immediate_parent')
        if coordinate_frame not in ('immediate_parent', 'group_v2'):
            raise ValueError('UNKNOWN_LOCAL_COORDINATE_FRAME')
        repair_mode = self.config.get('local_repair_mode', 'whole_response')
        if repair_mode not in ('whole_response', 'geometry_patch', 'component_patch_v1'):
            raise ValueError('UNKNOWN_LOCAL_REPAIR_MODE')
        if repair_mode in ('geometry_patch', 'component_patch_v1') and coordinate_frame != 'group_v2':
            raise ValueError('GEOMETRY_PATCH_REQUIRES_GROUP_FRAME')
        from .local_component_edits import validate_geometry_config
        component_geometry = validate_geometry_config(self.config)
        local_prompt = ('dsl_synthesis/grounded_group_frame.md' if coordinate_frame == 'group_v2'
                        else 'dsl_synthesis/grounded_local.md')
        prompt_contract=self.config.get('local_prompt_contract','legacy')
        if prompt_contract not in ('legacy','consistent_v1'):
            raise ValueError('UNKNOWN_LOCAL_PROMPT_CONTRACT')
        from .local_structure import STRUCTURES,structure_errors
        local_structure=self.config.get('local_structure','nested')
        if local_structure not in STRUCTURES:raise ValueError('UNKNOWN_LOCAL_STRUCTURE')
        if local_structure!='nested' and (coordinate_frame!='group_v2' or prompt_contract!='consistent_v1'):
            raise ValueError('LOCAL_LEAVES_REQUIRE_CONSISTENT_GROUP_CONTRACT')
        content_contract = self.config.get('source_content_contract')
        if content_contract not in (None, 'source_content_v1', 'source_execution_v2'):
            raise ValueError('UNKNOWN_SOURCE_CONTENT_CONTRACT')
        if content_contract and local_structure != 'semantic_leaves_v1':
            raise ValueError('SOURCE_CONTENT_CONTRACT_REQUIRES_LEAVES')
        from .local_object_contract import (object_output_mode, independent_property_errors,
            parse_unique_json, normalize_envelope_metadata, object_prompt)
        object_contract = self.config.get('local_object_contract')
        object_output_mode(content_contract, False, object_contract)
        issue_contract = self.config.get('local_property_issue_contract')
        if issue_contract not in (None, 'independent_v1'):
            raise ValueError('UNKNOWN_LOCAL_PROPERTY_ISSUE_CONTRACT')
        if repair_mode=='component_patch_v1' and (object_contract!='json_object_v2' or
                issue_contract!='independent_v1' or local_structure!='semantic_leaves_v1'):
            raise ValueError('COMPONENT_PATCH_REQUIRES_UNIQUE_OBJECT_LEAVES_AND_PROPERTY_GATE')
        frame_contract=self.config.get('local_coordinate_contract')
        if frame_contract not in (None,'declared_source_frame_v1'):
            raise ValueError('UNKNOWN_LOCAL_COORDINATE_CONTRACT')
        if frame_contract and (coordinate_frame!='group_v2' or local_structure!='semantic_leaves_v1'
                or content_contract!='source_execution_v2' or object_contract!='json_object_v2'):
            raise ValueError('DECLARED_FRAME_REQUIRES_GROUP_LEAVES_UNIQUE_INVENTORY')
        evidence_geometry=self.config.get('local_evidence_geometry_contract')
        if evidence_geometry not in (None,'bounded_detector_boxes_v1'):
            raise ValueError('UNKNOWN_SOURCE_EVIDENCE_GEOMETRY_CONTRACT')
        if evidence_geometry and not frame_contract:
            raise ValueError('SOURCE_EVIDENCE_GEOMETRY_REQUIRES_DECLARED_FRAME')
        response_boundary=self.config.get('local_response_boundary_contract')
        if response_boundary not in (None,'source_json_boundary_v1'):
            raise ValueError('UNKNOWN_SOURCE_RESPONSE_BOUNDARY_CONTRACT')
        if response_boundary and not frame_contract:
            raise ValueError('SOURCE_RESPONSE_BOUNDARY_REQUIRES_DECLARED_FRAME')
        from .source_split_charts import ChartCompletionRejected,chart_requests,complete_chart_leaves
        from .chart_response_contract import validate_config as validate_chart_response_config
        chart_response_contract=validate_chart_response_config(self.config)
        chart_contract=self.config.get('local_chart_completion_contract')
        if chart_contract not in (None,'source_split_charts_v1'):
            raise ValueError('UNKNOWN_SOURCE_CHART_COMPLETION_CONTRACT')
        if chart_contract and (not frame_contract or response_boundary!='source_json_boundary_v1'):
            raise ValueError('SPLIT_CHART_REQUIRES_DECLARED_FRAME_AND_BOUNDARY')
        skeleton_schema=self.config.get('local_skeleton_schema_contract')
        if skeleton_schema not in (None,'source_shallow_schema_v1'):
            raise ValueError('UNKNOWN_SOURCE_SKELETON_SCHEMA_CONTRACT')
        if skeleton_schema and not chart_contract:
            raise ValueError('SHALLOW_SCHEMA_REQUIRES_SPLIT_SKELETON')
        from .source_box_skeleton import validate_config as validate_box_config
        box_contract=validate_box_config(self.config)
        from .source_chart_request_path import validate_config as validate_chart_path_config
        chart_path_contract=validate_chart_path_config(self.config)
        from .source_inner_text_box import validate_config as validate_inner_box_config
        inner_box_contract=validate_inner_box_config(self.config)
        from .source_explicit_label_owner import validate_config as validate_label_owner_config
        label_owner_contract=validate_label_owner_config(self.config)
        from .source_empty_chart_surface import validate_config as validate_empty_surface_config,declared_surfaces
        empty_surface_contract=validate_empty_surface_config(self.config)
        chart_leaf_limit=self.config.get('local_chart_leaf_limit',4)
        if chart_contract and (type(chart_leaf_limit) is not int or chart_leaf_limit<1):
            raise ValueError('INVALID_SOURCE_CHART_LEAF_LIMIT')
        from .source_repair_routing import validate_routing_config
        repair_routing = validate_routing_config(self.config)
        chart_leaves_used=0
        repairs_left = int(self.config.get('local_validation_repairs', 2))
        checkpoint_contract=self.config.get('local_checkpoint_contract')
        if checkpoint_contract not in (None,'group_checkpoints_v1'):
            raise ValueError('UNKNOWN_GROUP_CHECKPOINT_CONTRACT')
        if self.config.get('local_checkpoint_source') and not checkpoint_contract:
            raise ValueError('GROUP_CHECKPOINT_SOURCE_REQUIRES_CONTRACT')
        checkpoints=None
        if checkpoint_contract:
            from .group_checkpoints import GroupCheckpoints,checkpoint_binding
            checkpoints=GroupCheckpoints(work_dir/'group-checkpoints',
                checkpoint_binding(self,sample,data),repairs_left,self.config.get('local_checkpoint_source'))
            repairs_left-=checkpoints.used
        def spend_local_repair():
            nonlocal repairs_left
            if repairs_left<=0:return False
            repairs_left-=1
            if checkpoints:checkpoints.consume_repair()
            return True
        audit = []
        for group, parent in zip(data['groups'], dsl['children']):
            directory = work_dir / 'local_evidence' / group['id']
            evidence = local_evidence(group, data['groups'], atoms, sample.screenshot, directory,
                                      native_reference=sample.native_screenshot)
            if supplemental_atoms is not None:
                from .supplemental_source_ocr import group_evidence
                evidence['supplemental_source_text'] = group_evidence(group, data['groups'], supplemental_atoms)
                write_json(directory/'evidence.json', evidence)
            if content_contract:
                from .source_content_contract import ownership_context
                evidence['source_ownership'] = ownership_context(group, data['groups'], atoms)
                write_json(directory/'evidence.json', evidence)
            if frame_contract:
                from .source_coordinate_frame import source_frame_prompt
                evidence=self.prepare_local_source_evidence(evidence,parent,sample,canvas,directory)
                write_json(directory/'evidence.json',evidence)
                prompt=source_frame_prompt(self.prompts,spec,parent,evidence,canvas,
                    template=('dsl_synthesis/declared_source_skeleton.md' if chart_contract
                              else 'dsl_synthesis/declared_source_frame.md'),
                    geometry_contract=evidence_geometry,schema_contract=skeleton_schema,
                    box_contract=box_contract)
                if evidence_geometry:
                    from .source_coordinate_frame import model_evidence
                    # A checkpoint proxy may have restored original crop/evidence bytes.
                    # Save the exact post-proxy model view, not a stale pre-reuse view.
                    write_json(directory/'model-input-evidence.json',model_evidence(
                        read_json(directory/'evidence.json'),parent,evidence_geometry))
            elif prompt_contract=='consistent_v1':
                from .local_prompt_contract import local_prompt as build_local_prompt
                prompt=build_local_prompt(self.prompts,spec,parent,evidence,canvas,coordinate_frame,local_structure)
            else:
                prompt = self.prompts.render(local_prompt, dsl_spec=spec,
                           parent_dsl=stringify_json(parent), atomic_components=stringify_json(evidence))
                prompt += self.canvas_prompt(sample)
            if self.config.get('source_layout_evidence'):
                prompt += self.prompts.load('dsl_synthesis/source_layout_evidence.md')
            if self.config.get('source_completeness_contract'):
                prompt += self.prompts.load('dsl_synthesis/source_completeness.md')
            if content_contract:
                prompt += self.prompts.load('dsl_synthesis/source_content_contract.md')
            if content_contract == 'source_execution_v2' and not frame_contract:
                prompt += self.prompts.load('dsl_synthesis/source_execution_v2.md')
            if supplemental_atoms is not None:
                prompt += self.prompts.load('dsl_synthesis/supplemental_source_text.md')
            if object_contract == 'json_object_v2' and not frame_contract:
                prompt = object_prompt(prompt)
            if frame_contract:
                prompt=prompt.replace('All style values use the canonical crop frame.',
                    'All style values use canonical pixels; offsets follow the response coordinate_frame.')
            if repair_routing:
                from .source_repair_routing import format_preflight_prompt
                prompt= format_preflight_prompt(prompt,repair_routing,box_contract)
            initial_prompt=prompt
            if self.config.get('leaf_paint_contract'):
                from .leaf_paint_layers import source_prompt as paint_source_prompt
                prompt += paint_source_prompt(self.config['leaf_paint_contract'])
                initial_prompt = prompt
            if chart_path_contract:
                from .source_chart_request_path import prompt_suffix as chart_path_prompt
                prompt += chart_path_prompt(chart_path_contract)
                initial_prompt = prompt
            if inner_box_contract:
                from .source_inner_text_box import prompt_suffix as inner_box_prompt
                prompt += inner_box_prompt(inner_box_contract)
                initial_prompt = prompt
            if label_owner_contract:
                from .source_explicit_label_owner import prompt_suffix as label_owner_prompt
                prompt += label_owner_prompt(label_owner_contract)
                initial_prompt = prompt
            if empty_surface_contract:
                from .source_empty_chart_surface import prompt_suffix as empty_surface_prompt
                prompt += empty_surface_prompt(empty_surface_contract)
                initial_prompt = prompt
            if checkpoints:
                saved=checkpoints.load(group['id'],initial_prompt)
                if saved is not None:
                    children=saved['children']
                    errors,_=validate_local(children,parent)
                    errors+=structure_errors(children,local_structure)
                    if issue_contract=='independent_v1':errors+=independent_property_errors(children,actionable=True)
                    if errors:raise ValueError('GROUP_CHECKPOINT_REVALIDATION:'+','.join(errors))
                    dsl=attach_children_by_id(dsl,group['id'],children)
                    write_json(directory/'children.json',children)
                    entry={**saved['audit'],'checkpoint_reused':True,
                           'checkpoint_source':str(checkpoints.source)}
                    completion=entry.get('chart_completion',{})
                    from .source_empty_chart_surface import ROUTING_CONTRACTS
                    chart_leaves_used+=len(completion.get('capacity_leaf_ids',[])
                        if empty_surface_contract in ROUTING_CONTRACTS else completion.get('requested_leaves',[]))
                    if chart_contract and chart_leaves_used>chart_leaf_limit:
                        raise ValueError('SPLIT_CHART_PAGE_LEAF_LIMIT')
                    audit.append(entry)
                    checkpoints.accept(group['id'],children,entry,initial_prompt,
                        provenance={'reused_from':str(checkpoints.source),'new_generation_calls':0})
                    write_json(work_dir/'grounded-input-audit.json',audit)
                    continue
            attempts = []
            repair_base = None
            component_spec = None
            replan_base = None
            replan_spec = None
            source_validation = None
            source_responsibility = None
            chart_audit = None
            for attempt in range(2):
                if prompt_contract=='consistent_v1':
                    write_text(directory/f'attempt-{attempt}-prompt.txt',prompt)
                content = [{'text': prompt}, {'text': 'CLEAN FULL REFERENCE — context only'},
                           {'image': 'data:image/png;base64,'+encode_image(sample.screenshot)},
                           {'text': 'CLEAN GROUP CROP — reconstruct ONLY this region, no resize'},
                           {'image': 'data:image/png;base64,'+encode_image(directory/'crop.png')}]
                if (directory/'native-crop.png').exists():
                    content.extend([{'text':'NATIVE-DETAIL GROUP CROP — higher-resolution text evidence, NOT a larger group. Use group_relative_box/canonical crop units for DSL geometry; native pixel mapping is in the evidence.'},
                                    {'image':'data:image/png;base64,'+encode_image(directory/'native-crop.png')}])
                response = with_retries(self.client, [{'role':'user','content':content}],
                    object_output_mode(content_contract, repair_base is not None, object_contract), self.retry)
                write_text(directory/f'attempt-{attempt}.txt', response)
                raw_children = None
                try:
                    if response_boundary:
                        from .source_response_boundary import parse_source_object_response
                        raw_children,boundary_audit=parse_source_object_response(response)
                        write_json(directory/f'attempt-{attempt}-response-boundary.json',boundary_audit)
                    else:
                        raw_children = (parse_unique_json(response) if object_contract == 'json_object_v2'
                                        else extract_json_from_markdown(response))
                    if chart_path_contract and repair_base is None:
                        from .source_chart_request_path import normalize as normalize_chart_path
                        write_json(directory/f'attempt-{attempt}-chart-path-parsed.json',raw_children)
                        try:
                            raw_children,path_proof=normalize_chart_path(raw_children,parent,
                                self.source_evidence.bindings,chart_path_contract)
                        except ValueError as exc:
                            write_json(directory/f'attempt-{attempt}-chart-path-rejection.json',
                                {'schema':chart_path_contract,'error':str(exc)})
                            raise
                        write_json(directory/f'attempt-{attempt}-chart-path-normalized.json',raw_children)
                        write_json(directory/f'attempt-{attempt}-chart-path-proof.json',path_proof)
                    if inner_box_contract and repair_base is None:
                        from .source_inner_text_box import normalize as normalize_inner_box
                        write_json(directory/f'attempt-{attempt}-inner-box-parsed.json',raw_children)
                        try:
                            raw_children,inner_proof=normalize_inner_box(raw_children,parent,
                                self.source_evidence.bindings,inner_box_contract,
                                label_owner_contract=label_owner_contract)
                        except ValueError as exc:
                            write_json(directory/f'attempt-{attempt}-inner-box-rejection.json',
                                {'schema':inner_box_contract,'error':str(exc)})
                            raise
                        write_json(directory/f'attempt-{attempt}-inner-box-normalized.json',raw_children)
                        write_json(directory/f'attempt-{attempt}-inner-box-proof.json',inner_proof)
                    if box_contract and attempt==0:
                        from .source_box_skeleton import unpack as unpack_boxes
                        write_json(directory/'attempt-0-box-parsed.json',raw_children)
                        try:
                            raw_children,box_audit=unpack_boxes(raw_children,parent,self.source_evidence.bindings)
                        except ValueError as exc:
                            write_json(directory/'attempt-0-box-rejection.json',{'schema':box_contract,'error':str(exc)})
                            raise
                        write_json(directory/'attempt-0-box-canonical.json',raw_children)
                        write_json(directory/'attempt-0-box-proof.json',box_audit)
                    if repair_base is not None:
                        if component_spec is not None:
                            from .local_component_edits import apply_component_edits
                            raw_children, patch_audit = apply_component_edits(repair_base, raw_children, component_spec)
                            write_json(directory/f'attempt-{attempt}-component-audit.json',patch_audit)
                        else:
                            from .local_geometry_edits import apply_geometry_edits
                            raw_children = apply_geometry_edits(repair_base, raw_children)
                        write_json(directory/f'attempt-{attempt}-patched-group-frame.json', raw_children)
                    elif content_contract == 'source_execution_v2':
                        from .source_execution_contract import unpack_inventory, inventory_warnings
                        if frame_contract:
                            from .source_coordinate_frame import unpack_frame
                            raw_children,frame_audit=unpack_frame(raw_children,parent)
                            write_json(directory/f'attempt-{attempt}-coordinate-frame.json',frame_audit)
                        if object_contract == 'json_object_v2':
                            raw_children, metadata_edits = normalize_envelope_metadata(raw_children)
                            write_json(directory/f'attempt-{attempt}-envelope-normalization.json', {
                                'edits':metadata_edits, 'scope':'API metadata only; leaf content unchanged'})
                        inventory_mode=self.config.get('inventory_validation_mode','strict')
                        if inventory_mode not in ('strict','advisory'):
                            raise ValueError('UNKNOWN_INVENTORY_VALIDATION_MODE')
                        raw_children, inventory = unpack_inventory(raw_children, advisory=inventory_mode=='advisory')
                        write_json(directory/f'attempt-{attempt}-inventory.json', {
                            'items':inventory, 'validation_mode':inventory_mode,
                            'warnings':inventory_warnings(raw_children,inventory),
                            'scope':'Model-reported source coverage, not independently verified completeness. Auxiliary reference warnings do not prove missing rendered content.'})
                    if replan_base is not None:
                        from .source_repair_routing import merge_replan
                        write_json(directory/f'attempt-{attempt}-replan-proposal.json',raw_children)
                        raw_children, replan_audit = merge_replan(replan_base,raw_children,replan_spec)
                        write_json(directory/f'attempt-{attempt}-replan-audit.json',replan_audit)
                    children = raw_children
                    if coordinate_frame == 'group_v2':
                        from .group_frame import localize_children
                        children = localize_children(children, parent)
                        write_json(directory/f'attempt-{attempt}-localized.json', children)
                    if local_structure=='semantic_leaves_v1' and self.config.get('semantic_type_normalization'):
                        from .semantic_types import normalize_explicit_tags
                        normalized, type_changes = normalize_explicit_tags({'children':[{'children':children}]})
                        children = normalized['children'][0]['children']
                        write_json(directory/f'attempt-{attempt}-type-normalized.json',children)
                        write_json(directory/f'attempt-{attempt}-type-audit.json',type_changes)
                    if source_responsibility is None:
                        source_responsibility = self.bind_local_source_responsibility(children, parent, sample, canvas)
                        if source_responsibility is not None:
                            write_json(directory/'source-control-responsibility.json', source_responsibility)
                    children, source_repair = self.prevalidate_local_source(children, parent, sample, canvas, evidence)
                    if source_repair is not None:
                        write_json(directory/f'attempt-{attempt}-source-prevalidation.json', source_repair)
                        write_json(directory/f'attempt-{attempt}-source-prevalidated.json', children)
                    errors, warnings = validate_local(children, parent)
                    errors.extend(structure_errors(children,local_structure))
                    if issue_contract == 'independent_v1':
                        errors.extend(independent_property_errors(children, actionable=object_contract=='json_object_v2'))
                    from .source_repair_visibility import bounds_only
                    visibility_contract = self.config.get('source_repair_visibility_contract')
                    if content_contract == 'source_execution_v2' and (not errors or
                            visibility_contract and bounds_only(errors)):
                        from .source_execution_contract import normalize_weights, executable_errors, executable_schema_errors
                        children, weights = normalize_weights(children)
                        write_json(directory/f'attempt-{attempt}-weight-aliases.json', weights)
                        executable = executable_schema_errors if errors else executable_errors
                        paint_contract = self.config.get('leaf_paint_contract')
                        schema_config={'paint_contract':paint_contract} if paint_contract else {}
                        if inner_box_contract:schema_config['text_delegate_contract']=inner_box_contract
                        errors.extend(executable(children, parent, **schema_config))
                    if not children and evidence['atoms']:
                        errors.append('EMPTY_GROUP_WITH_VISIBLE_DETECTOR_EVIDENCE')
                    if chart_contract and not errors:
                        # Fail/retry the short skeleton before paying for geometry.
                        requested_charts=chart_requests(children,parent,empty_surface_contract)
                    visibility = None
                    if visibility_contract:
                        from .source_repair_visibility import record
                        visibility = record(children,parent,evidence,errors,
                            self.source_evidence.bindings,source_responsibility,
                            **({'text_delegate_contract':inner_box_contract} if inner_box_contract else {}))
                        write_json(directory/f'attempt-{attempt}-source-repair-visibility.json',visibility)
                        if not errors and not visibility['readiness']['eligible']:
                            raise ValueError('SOURCE_REPAIR_VISIBILITY_UNSAFE_STATE')
                    if (visibility['readiness']['eligible'] if visibility is not None else not errors):
                        try:
                            source_errors, source_validation = self.validate_local_source_with_responsibility(
                                children, parent, sample, canvas, evidence, source_validation, source_responsibility)
                        except (ValueError,TypeError,RuntimeError) as exc:
                            if visibility is not None:
                                visibility.update(source_evaluated=True,source_exception=str(exc))
                                write_json(directory/f'attempt-{attempt}-source-repair-visibility.json',visibility)
                            raise
                        if visibility is not None:
                            visibility.update(source_evaluated=True,source_errors=source_errors)
                            write_json(directory/f'attempt-{attempt}-source-repair-visibility.json',visibility)
                        if source_validation is not None:
                            write_json(directory/f'attempt-{attempt}-source-content-validation.json', source_validation)
                        errors.extend(source_errors)
                    if chart_contract and not errors:
                        remaining=chart_leaf_limit-chart_leaves_used
                        requested_surfaces=declared_surfaces(children,empty_surface_contract)
                        if len(requested_charts)+len(requested_surfaces)>remaining:
                            raise ChartCompletionRejected('SPLIT_CHART_PAGE_LEAF_LIMIT')
                        chart_leaves_used+=len(requested_charts)+len(requested_surfaces)
                        chart_skeleton=deepcopy(children)
                        if chart_path_contract:
                            write_json(directory/'chart-request-skeleton.json',chart_skeleton)
                        children,chart_audit=complete_chart_leaves(children,parent,sample,canvas,
                            self.client,self.retry,self.prompts,directory/f'chart-completion-{attempt}',
                            spend_local_repair,remaining,response_contract=chart_response_contract,
                            **({'empty_surface_contract':empty_surface_contract,
                                'source_bindings':self.source_evidence.bindings} if empty_surface_contract else {}))
                        if chart_path_contract:
                            from .source_chart_request_path import consumption_proof
                            write_json(directory/'chart-request-completed.json',children)
                            write_json(directory/'chart-request-consumption.json',consumption_proof(
                                chart_skeleton,children,chart_audit,parent,self.source_evidence.bindings))
                        write_json(directory/'chart-completion.json',chart_audit)
                        post_errors=independent_property_errors(children,actionable=True)
                        post_errors+=executable_errors(children,parent,
                            **({'text_delegate_contract':inner_box_contract} if inner_box_contract else {}))
                        if post_errors:
                            raise ChartCompletionRejected('SPLIT_CHART_EXECUTABLE:'+','.join(post_errors))
                except ChartCompletionRejected as exc:
                    # A failed chart cannot rewrite already valid text/layout or
                    # start an additional whole-group repair loop.
                    write_json(directory/'chart-stage-failure.json',{'attempt':attempt,'error':str(exc),
                        'chart_leaves_used':chart_leaves_used,'repairs_left':repairs_left,
                        'skeleton_whole_response_retry':False})
                    # Persist the terminal group attempt before the early raise.
                    # Chart failures remain failures and never gain a group retry.
                    attempts.append({'attempt':attempt,
                        'errors':['SOURCE_CHART_STAGE_REJECTED:'+str(exc)],
                        'warnings':warnings,'terminal_stage':'chart_completion',
                        'skeleton_passed_before_chart':True,
                        'json_object_mode':object_output_mode(content_contract,repair_base is not None,object_contract),
                        'property_issue_contract':issue_contract,
                        'response_contract':('bounded_source_envelope_v1' if replan_spec is not None else
                            'component_patch_v1' if component_spec is not None else
                            'geometry_patch' if repair_base is not None else 'whole_response'),
                        'prompt_contract':prompt_contract,'local_structure':local_structure})
                    write_json(directory/'validation.json',attempts)
                    raise ValueError('SOURCE_CHART_STAGE_REJECTED:'+group['id']+':'+str(exc)) from exc
                except (ValueError, TypeError) as exc:
                    errors, warnings = ['LOCAL_JSON_OR_COORDINATE_PARSE:'+str(exc)[:600]], []
                attempts.append({'attempt': attempt, 'errors': errors, 'warnings': warnings,
                                 'json_object_mode':object_output_mode(content_contract, repair_base is not None, object_contract),
                                 'property_issue_contract':issue_contract,
                                 'response_contract':('bounded_source_envelope_v1' if replan_spec is not None else
                                                      'component_patch_v1' if component_spec is not None else
                                                      'geometry_patch' if repair_base is not None else 'whole_response'),
                                 'prompt_contract':prompt_contract,'local_structure':local_structure})
                write_json(directory/'validation.json', attempts)
                if not errors: break
                if attempt or repairs_left <= 0:
                    raise ValueError('LOCAL_DSL_REJECTED:'+group['id']+':'+','.join(errors))
                spend_local_repair()
                patch_prompt = None
                if repair_routing:
                    from .source_repair_routing import decide,build_replan_spec
                    write_json(directory/'repair-routing-source.json',{
                        'raw_children':raw_children,
                        'validated_children':children if isinstance(raw_children,list) else None})
                    decision = decide(raw_children,parent,errors,repair_routing)
                    if decision['route']=='bounded_source_envelope':
                        try:
                            replan_spec=build_replan_spec(raw_children,parent,errors,children,repair_routing)
                            replan_base=raw_children
                            write_json(directory/'source-replan-spec.json',replan_spec)
                        except (ValueError,TypeError,KeyError):
                            # Invalid explicit dependencies acquire no new authority.
                            decision['route']='existing_fallback'
                            decision['integration_abstention']='Invalid declared dependency; original repair path retained'
                    write_json(directory/'repair-routing.json',{
                        'decision':decision,'repairs_left_after_spend':repairs_left,
                        'cumulative_limit':int(self.config.get('local_validation_repairs',2)),
                        'one_existing_group_repair':True})
                if replan_spec is None and repair_mode=='component_patch_v1' and isinstance(raw_children,list) and raw_children:
                    from .local_component_edits import component_repair_spec, component_patch_prompt
                    try:
                        component_spec=component_repair_spec(raw_children,parent,errors,
                            geometry_contract=component_geometry)
                        patch_prompt=component_patch_prompt(raw_children,component_spec)
                        repair_base=raw_children
                        write_json(directory/'component-repair-spec.json',component_spec)
                    except (ValueError,TypeError):
                        component_spec=None
                        attempts[-1]['patch_fallback']='Unattributed/unparseable component error; existing whole-response repair only'
                        write_json(directory/'validation.json',attempts)
                if (repair_mode == 'geometry_patch' and isinstance(raw_children, list) and raw_children
                        and all(':CHILD_OUTSIDE_PARENT:' in error for error in errors)):
                    from .local_geometry_edits import geometry_patch_prompt
                    try:
                        patch_prompt = geometry_patch_prompt(raw_children, errors,
                            parent if content_contract == 'source_execution_v2' else None)
                        repair_base = raw_children
                    except (ValueError, TypeError):
                        attempts[-1]['patch_fallback']='Unpatchable source schema; one existing whole-response repair instead'
                        write_json(directory/'validation.json', attempts)
                if patch_prompt is not None:
                    if component_spec is not None:
                        repair_evidence=evidence
                        if frame_contract:
                            from .source_coordinate_frame import model_evidence
                            repair_evidence=model_evidence(evidence,parent,evidence_geometry)
                        if evidence.get('source_visible_regions'):
                            repair_evidence=deepcopy(repair_evidence)
                            repair_evidence.pop('source_visible_regions',None)
                        if evidence.get('source_chromatic_components'):
                            repair_evidence=deepcopy(repair_evidence)
                            repair_evidence.pop('source_chromatic_components',None)
                        prompt=patch_prompt+'\nFALLIBLE SOURCE EVIDENCE:\n'+stringify_json(repair_evidence)
                        if evidence.get('source_visible_regions'):
                            from .source_region_evidence import source_prompt
                            prompt+=source_prompt(evidence['source_visible_regions'])
                    else:
                        prompt += '\nREPAIR STAGE: the output contract below overrides the initial response format. The source geometry remains in GROUP coordinates; validation errors describe converted immediate-parent-relative geometry.\n'+patch_prompt
                else:
                    if frame_contract:
                        prompt += ('\nRepair the invalid prior response. Return the FULL JSON object with exactly '
                            'coordinate_frame,inventory,children. Choose group_px or canvas_px for all offsets. '
                            'Keep all visible content. Errors:\n'+stringify_json(errors))
                        if chart_contract:
                            prompt += ('\nEvery leaf needs style:{width:NUMBER,height:NUMBER,offset:[x,y]}. '
                                'The offset field belongs INSIDE style, never at leaf top level. '
                                'Keep original leaves/text/inventory; repair only invalid fields from the source. '
                                'Skeleton still uses chartRequest, never chartGeometry or point/bar lists.')
                        if skeleton_schema and any('DECLARED_FRAME_SHALLOW_ONLY' in e for e in errors):
                            from .source_shallow_schema import nesting_diagnostics,shallow_repair_prompt
                            diagnostic=nesting_diagnostics(raw_children)
                            write_json(directory/f'attempt-{attempt}-nesting-diagnostics.json',diagnostic)
                            prompt+=shallow_repair_prompt(raw_children)
                    elif object_contract == 'json_object_v2':
                        prompt += ('\nRepair this invalid prior source-inventory JSON object using the same evidence. '
                            'Return the FULL object with exactly inventory and children keys, NOT an array or a patch. '
                            'Retain unrelated content and emit every object key exactly once. Errors:\n'+stringify_json(errors))
                    else:
                        prompt += '\nRepair this invalid prior children array using the same evidence. Errors:\n'+stringify_json(errors)
                    if (content_contract == 'source_execution_v2' and
                            any(error.startswith(('SOURCE_CONTENT_OMISSION_CONFLICT:',
                                                  'SOURCE_CONTROL_OMISSION_CONFLICT:')) for error in errors)):
                        fields='coordinate_frame,inventory,children' if frame_contract else 'inventory and children'
                        prompt += '\nThis is a full source-inventory envelope repair, not a geometry-only patch. Return the original JSON object with exactly '+fields+' keys; update leaf_ids when adding an explicit text owner, retain unrelated leaves, and keep source ownership occurrence-specific.'
                    if coordinate_frame == 'group_v2' and not frame_contract:
                        prompt += '\nThe validator reports converted immediate-parent-relative xywh. Your replacement JSON must still use the shared GROUP-frame offsets at EVERY depth. Fix parent containment or mistaken source boxes, not the coordinate protocol.'
                    prompt += '\nPRIOR RESPONSE:\n'+response
                if replan_spec is not None:
                    from .source_repair_routing import replan_prompt
                    prompt=replan_prompt(initial_prompt,replan_base,replan_spec)
                if box_contract and repair_base is None:
                    from .source_box_skeleton import repair_output_prompt
                    prompt+=repair_output_prompt()
                if self.config.get('leaf_paint_contract') and paint_source_prompt(
                        self.config['leaf_paint_contract']) not in prompt:
                    prompt += paint_source_prompt(self.config['leaf_paint_contract'])
                if chart_path_contract and chart_path_prompt(chart_path_contract) not in prompt:
                    prompt += chart_path_prompt(chart_path_contract)
                if empty_surface_contract and empty_surface_prompt(empty_surface_contract) not in prompt:
                    prompt += empty_surface_prompt(empty_surface_contract)
                if inner_box_contract and inner_box_prompt(inner_box_contract) not in prompt:
                    prompt += inner_box_prompt(inner_box_contract)
                if label_owner_contract and label_owner_prompt(label_owner_contract) not in prompt:
                    prompt += label_owner_prompt(label_owner_contract)
                if evidence.get('source_chromatic_components'):
                    from .source_chromatic_components import source_prompt as chromatic_prompt
                    if chromatic_prompt(evidence['source_chromatic_components']) not in prompt:
                        prompt += chromatic_prompt(evidence['source_chromatic_components'])
            if inner_box_contract:
                write_json(directory/'inner-box-pre-namespace.json',children)
                children = namespace_children(children, group['id'],text_delegate_contract=inner_box_contract)
            else:
                children = namespace_children(children, group['id'])
            dsl = attach_children_by_id(dsl, group['id'], children)
            write_json(directory/'children.json', children)
            entry={'group_id':group['id'], 'all_atoms':len(atoms),
                          'coordinate_frame':coordinate_frame,
                          'local_repair_mode':repair_mode,
                          'local_structure':local_structure,
                          'selected_atoms':evidence['selected_atom_count'], 'attempts':attempts}
            if chart_audit is not None:entry['chart_completion']=chart_audit
            if checkpoints:
                entry['checkpoint_reused']=False
                checkpoints.accept(group['id'],children,entry,initial_prompt)
            audit.append(entry)
            write_json(work_dir/'grounded-input-audit.json', audit)
        write_json(work_dir/'unified_dsl.json', dsl)
        return dsl

    def feedback_groups(self, sample: Sample, work_dir: Path):
        if self.config.get('grouping_mode', 'legacy') == 'grounded_v1' and self.config.get('method_variant') != 'direct':
            # Fail closed instead of quietly feeding old grouping to feedback.
            return read_json(work_dir/'grouping/accepted_function.json')
        return read_json(sample.grouping_json)

    def feedback_region_limit(self):
        return int(self.config.get('max_local_groups', 8)) if self.config.get('grouping_mode') == 'grounded_v1' else 6

    def generate_code(self, sample: Sample, dsl: dict[str, Any], target: str, work_dir: Path) -> Path:
        canvas = self.canvas_for(sample)
        canvas.check_dsl(dsl)
        execution_codegen = self.config.get('execution_codegen')
        if execution_codegen == 'leaf_scaffold_v1':
            if target != 'react_native':
                raise ValueError('EXECUTION_CODEGEN_UNSUPPORTED')
            from .leaf_execution import build_leaf_plan, leaf_codegen_prompt, compile_leaf_module
            style_contract = self.config.get('leaf_style_contract', 'legacy_v1')
            paint_contract = self.config.get('leaf_paint_contract')
            plan = build_leaf_plan(dsl, canvas, style_contract=style_contract, paint_contract=paint_contract)
            from .leaf_codegen_routing import validate_config as validate_empty_registry_config, route
            empty_contract=validate_empty_registry_config(self.config)
            static_source,routing=route(plan,empty_contract)
            write_json(work_dir/'leaf-plan.json', plan)
            if paint_contract:
                write_json(work_dir/'leaf-paint-layers.json', plan['paint_layers'])
                from .leaf_paint_layers import opaque_cover_risks
                write_json(work_dir/'leaf-opaque-cover-risks.json', opaque_cover_risks(plan))
            if empty_contract:
                write_json(work_dir/'leaf-codegen-decision.json',routing)
            if static_source is not None:
                source=static_source
                write_text(work_dir/'leaf-codegen-static.tsx',source)
            else:
                prompt = leaf_codegen_prompt(dsl, canvas, style_contract=style_contract, paint_contract=paint_contract) + self.canvas_prompt(sample) + self.asset_prompt(sample)
                if self.config.get('leaf_viewport_contract'):
                    prompt += self.prompts.load('codegen/leaf_viewport_contract.md')
                prompt += self.installed_codegen_prompt(target, work_dir)
                write_text(work_dir/'leaf-codegen-prompt.txt', prompt)
                response = with_retries(self.client, self.codegen_reference_message(prompt, sample, work_dir),
                                        json_format=False, retry=self.retry)
                write_text(work_dir/'leaf-codegen-response.txt', response)
                source = extract_code_from_markdown(response, 'tsx')
            write_text(work_dir/'leaves.raw.tsx', source)
            source = self.normalize_codegen(source, target, work_dir, 'leaf-codegen')
            registry_contract = self.config.get('region_registry_contract', 'inline_v1')
            if registry_contract not in ('inline_v1', 'bound_arrow_v1', 'static_alias_v2'):
                raise ValueError('UNKNOWN_REGION_REGISTRY_CONTRACT')
            compiled = compile_leaf_module(dsl, canvas, source,
                allow_bound_arrows=registry_contract in ('bound_arrow_v1', 'static_alias_v2'),
                allow_static_aliases=registry_contract == 'static_alias_v2', style_contract=style_contract,
                paint_contract=paint_contract)
            output_path = work_dir/'initial.tsx'
            write_text(output_path, compiled)
            write_json(work_dir/'leaf-compilation.json', {
                'version': 'leaf_scaffold_v1', 'raw_sha256': hashlib.sha256(source.encode()).hexdigest(),
                'compiled_sha256': hashlib.sha256(compiled.encode()).hexdigest(),
                'registry_contract': registry_contract, 'warnings': plan['warnings'],
                'style_contract': style_contract,
                'scope': plan['scope']})
            return output_path
        if execution_codegen is not None:
            if execution_codegen != 'region_scaffold_v1' or target != 'react_native':
                raise ValueError('EXECUTION_CODEGEN_UNSUPPORTED')
            from .dsl_execution import region_codegen_prompt, compile_region_module
            from .geometry_contract import build_geometry_contract
            prompt = region_codegen_prompt(dsl, canvas) + self.canvas_prompt(sample) + self.asset_prompt(sample)
            prompt += self.installed_codegen_prompt(target,work_dir)
            write_text(work_dir/'region-codegen-prompt.txt', prompt)
            response = with_retries(self.client, self.reference_message(prompt, sample.screenshot, sample),
                                    json_format=False, retry=self.retry)
            write_text(work_dir/'region-codegen-response.txt', response)
            region_source = extract_code_from_markdown(response, 'tsx')
            write_text(work_dir/'regions.raw.tsx', region_source)
            region_source = self.normalize_codegen(region_source, target, work_dir, 'region-codegen')
            registry_contract=self.config.get('region_registry_contract','inline_v1')
            if registry_contract not in ('inline_v1','bound_arrow_v1','static_alias_v2'):
                raise ValueError('UNKNOWN_REGION_REGISTRY_CONTRACT')
            compiled = compile_region_module(dsl, canvas, region_source,
                allow_bound_arrows=registry_contract in ('bound_arrow_v1','static_alias_v2'),
                allow_static_aliases=registry_contract=='static_alias_v2')
            output_path = work_dir/'initial.tsx'
            write_text(output_path, compiled)
            write_json(work_dir/'geometry-contract.json', build_geometry_contract(dsl, canvas))
            write_json(work_dir/'region-compilation.json', {
                'version':'region_scaffold_v1','raw_sha256':hashlib.sha256(region_source.encode()).hexdigest(),
                'registry_contract':registry_contract,
                'compiled_sha256':hashlib.sha256(compiled.encode()).hexdigest(),
                'scope':'Program-owned top-level placement only; model interiors require render verification.'})
            return output_path
        prompt_path = self.config["prompts"]["codegen"][target]
        prompt = self.prompts.render(prompt_path, unified_dsl=stringify_json(dsl))
        prompt += self.canvas_prompt(sample)
        variant = self.config.get("method_variant", "original")
        if variant not in {"original", "h2_geometry"}:
            raise ValueError("Unknown method_variant")
        if variant == "h2_geometry":
            from .geometry_contract import build_geometry_contract, contract_prompt
            contract = build_geometry_contract(dsl, canvas)
            write_json(work_dir / "geometry-contract.json", contract)
            prompt += contract_prompt(contract)
        if self.config.get('execution_contract', False):
            from .execution_evidence import ownership_prompt
            prompt += self.prompts.load('codegen/execution_guard.md')
            prompt += ownership_prompt(read_json(sample.uied_json))
        prompt += self.asset_prompt(sample)
        prompt += self.installed_codegen_prompt(target,work_dir)
        response = with_retries(
            self.client,
            self.reference_message(prompt, sample.screenshot, sample),
            json_format=False,
            retry=self.retry,
        )
        code = extract_code_from_markdown(response, self.language_for_target(target))
        code = self.normalize_codegen(code, target, work_dir)
        output_path = work_dir / f"initial.{self.extension_for_target(target)}"
        write_text(output_path, code)
        return output_path

    def refine_with_rendering(
        self,
        sample: Sample,
        code_path: Path,
        target: str,
        work_dir: Path,
        command_template: list[str],
        max_rounds: int,
    ) -> Path:
        if max_rounds < 0:
            raise ValueError("max_rounds must be nonnegative")
        renderer = CommandRenderer(command_template)
        current_code_path = code_path
        render_cfg = self.config["render"]
        # Missing fields retain the old configuration semantics; new configs opt
        # into full-canvas evaluation and a fixed, preregistered endpoint.
        metric_mode = render_cfg.get("metric_mode", "legacy_center")
        stop_policy = render_cfg.get("stop_policy", "legacy_threshold")
        if metric_mode not in {"legacy_center", "fullpage"} or stop_policy not in {"legacy_threshold", "fixed_rounds"}:
            raise ValueError("Unknown metric_mode or stop_policy")
        if metric_mode == "fullpage":
            from .fullpage_metrics import FullpageClip, fullframe_ssim, load_srgb
            scorer = FullpageClip(Path(render_cfg.get("clip_cache_dir", "~/.cache/clip")).expanduser(),
                                  render_cfg.get("metric_device", "cpu"))
            reference, _ = load_srgb(sample.screenshot, assume_untagged_srgb=True)
            metric_name = "clip_letterbox_canonical_v1"
        else:
            from .scoring import ClipScorer
            scorer = ClipScorer()
            metric_name = "clip_legacy_center"
        canvas = self.canvas_for(sample)
        history: list[dict[str, Any]] = []

        # max_rounds bounds feedback/generation rounds, not verification renders.
        # Initial output plus every repair must be rendered, including the last one.
        for round_index in range(max_rounds + 1):
            round_dir = work_dir / f"round_{round_index}"
            stage = "render"
            record: dict[str, Any] = {"round": round_index, "code": str(current_code_path),
                                      "code_sha256": hashlib.sha256(current_code_path.read_bytes()).hexdigest()}
            try:
                result = renderer.render(current_code_path, round_dir, width=canvas.width, height=canvas.height)
                record["screenshot"] = str(result.screenshot)
                stage = "canvas_validation"
                canvas.check_image(result.screenshot)
                stage = "metric"
                if metric_mode == "fullpage":
                    candidate, _ = load_srgb(result.screenshot, assume_untagged_srgb=True)
                    metrics = {**fullframe_ssim(reference, candidate), **scorer.score(reference, candidate)}
                    score = metrics[metric_name]
                else:
                    score = scorer.score(sample.screenshot, result.screenshot)
                    metrics = {metric_name: score}
                if not all(math.isfinite(value) for value in metrics.values()):
                    raise ValueError("NONFINITE_METRIC")
                record.update(status="scored", score=score, metric=metric_name, metrics=metrics,
                              screenshot_sha256=hashlib.sha256(result.screenshot.read_bytes()).hexdigest())
            except Exception as exc:
                record.update(status="failed", failure_stage=stage, error=str(exc))
                history.append(record)
                write_json(work_dir / "render-history.json", history)
                raise
            history.append(record)
            write_json(work_dir / "render-history.json", history)
            if round_index == max_rounds or (stop_policy == "legacy_threshold" and score >= float(render_cfg.get("success_clip_threshold", 1.0))):
                break

            feedback_variant = self.config.get("feedback_variant", "standard_v1")
            if feedback_variant not in {"standard_v1", "grounded_v2", "measured_v3", "measured_edits_v4"}:
                raise ValueError("Unknown feedback variant")
            if feedback_variant in {'measured_v3', 'measured_edits_v4'}:
                from .execution_evidence import evidence, feedback_prompt
                from .feedback_evidence import grounded_messages
                metadata = read_json(result.screenshot.with_suffix('.json'))
                # All renderers put read-only diagnostics in the same field.
                diagnostics = metadata.get('diagnostics', metadata)
                if 'textGeometry' not in diagnostics:
                    raise ValueError('MEASURED_FEEDBACK_REQUIRES_TEXT_GEOMETRY')
                measured = evidence(read_json(sample.uied_json), diagnostics)
                write_json(work_dir / f'round_{round_index}_measured_evidence.json', measured)
                prompt = self.prompts.load('refinement/measured_repair.md')
                source = current_code_path.read_text(encoding='utf-8')
                use_edits = feedback_variant == 'measured_edits_v4'
                if use_edits:
                    prompt = prompt.replace('Return complete runnable TSX only.', 'Return bounded exact edits in JSON, not a complete source file.')
                    prompt += self.prompts.load('refinement/measured_edits.md')
                    prompt += '\nCURRENT_SOURCE_SHA256: ' + hashlib.sha256(source.encode('utf-8')).hexdigest()
                prompt += canvas.prompt() + self.asset_prompt(sample)
                prompt += '\nMEASURED DIAGNOSTICS:\n' + feedback_prompt(measured)
                prompt += '\nCURRENT CODE:\n' + source
                if self.config.get('method_variant') == 'h2_geometry':
                    from .geometry_contract import contract_prompt
                    prompt += contract_prompt(read_json(work_dir / 'geometry-contract.json'))
                messages, image_evidence = grounded_messages(prompt, sample.screenshot, result.screenshot,
                                                             self.feedback_groups(sample, work_dir),
                                                             max_regions=self.feedback_region_limit())
                write_json(work_dir / f'round_{round_index}_feedback_evidence.json', image_evidence)
                response = with_retries(self.client, messages, json_format=use_edits, retry=self.retry)
                if use_edits:
                    from .exact_edits import apply_exact_edits
                    write_text(work_dir / f'round_{round_index}_edit_response.txt', response)
                    edits = extract_json_from_markdown(response)
                    next_source = apply_exact_edits(source, edits)
                    write_json(work_dir / f'round_{round_index}_edit_audit.json', {
                        'source_sha256': hashlib.sha256(source.encode('utf-8')).hexdigest(),
                        'result_sha256': hashlib.sha256(next_source.encode('utf-8')).hexdigest(),
                        'edit_count': len(edits['edits']), 'policy': 'exact-unique-nonoverlapping-atomic-v1',
                        'note': 'Applied does not mean compilable or visually improved; final render still required.'})
                else:
                    next_source = extract_code_from_markdown(response, self.language_for_target(target))
                current_code_path = work_dir / f'round_{round_index + 1}.{self.extension_for_target(target)}'
                write_text(current_code_path, next_source)
                continue
            report_prompt = self.prompts.load("refinement/grounded_defect_report.md" if feedback_variant == "grounded_v2"
                                              else self.config["prompts"]["defect_report"])
            report_prompt += canvas.prompt()
            report_prompt += self.asset_prompt(sample)
            if feedback_variant == "grounded_v2":
                from .feedback_evidence import grounded_messages
                report_messages, evidence = grounded_messages(report_prompt, sample.screenshot, result.screenshot,
                                                              self.feedback_groups(sample, work_dir),
                                                              max_regions=self.feedback_region_limit())
                write_json(work_dir / f"round_{round_index}_feedback_evidence.json", evidence)
            else:
                report_messages = two_image_message(report_prompt, encode_image(sample.screenshot), encode_image(result.screenshot))
            defect_report = with_retries(
                self.client,
                report_messages,
                json_format=False,
                retry=self.retry,
            )
            write_text(work_dir / f"round_{round_index}_defect_report.md", defect_report)

            refine_prompt = self.prompts.render(
                self.config["prompts"]["refinement"][target],
                current_code=current_code_path.read_text(encoding="utf-8"),
                defect_report=defect_report,
            )
            refine_prompt += canvas.prompt()
            refine_prompt += self.asset_prompt(sample)
            if feedback_variant == "grounded_v2":
                refine_prompt += ("\nApply only well-supported local corrections. Check reference versus candidate "
                                  "direction and preserve already matching regions. Uncertain estimates are not "
                                  "commands to resize. Preserve asset identifiers. Do not invent missing assets.\n")
            if self.config.get("method_variant", "original") == "h2_geometry":
                from .geometry_contract import contract_prompt
                refine_prompt += contract_prompt(read_json(work_dir / "geometry-contract.json"))
            response = with_retries(
                self.client,
                text_message(refine_prompt),
                json_format=False,
                retry=self.retry,
            )
            next_code = extract_code_from_markdown(response, self.language_for_target(target))
            current_code_path = work_dir / f"round_{round_index + 1}.{self.extension_for_target(target)}"
            write_text(current_code_path, next_code)

        final_path = work_dir / f"final.{self.extension_for_target(target)}"
        # Keep a fixed endpoint, not a post-hoc best score selected with a new metric.
        write_text(final_path, current_code_path.read_text(encoding="utf-8"))
        shutil.copyfile(result.screenshot, work_dir / "final.png")
        write_json(work_dir / "final-selection.json", {
            "policy": "last-rendered-endpoint-v1", "score": score,
            "metric": metric_name, "metrics": metrics, "stop_policy": stop_policy, "round": round_index,
            "code_sha256": record["code_sha256"], "screenshot_sha256": record["screenshot_sha256"],
            "max_feedback_rounds": max_rounds,
        })
        return final_path

    @staticmethod
    def extension_for_target(target: str) -> str:
        return {"html": "html", "react_native": "tsx", "flutter": "dart", "arkts": "ets"}[target]

    @staticmethod
    def language_for_target(target: str) -> str:
        return {"html": "html", "react_native": "tsx", "flutter": "dart", "arkts": "ts"}[target]


def load_config(path: Path) -> dict[str, Any]:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the UniUI pipeline for one sample.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--sample-id", required=True)
    parser.add_argument("--target", choices=["html", "react_native", "flutter", "arkts"], required=True)
    parser.add_argument("--method", choices=["direct", "original", "h2_geometry"], help="Explicit condition; same renderer and evaluator")
    parser.add_argument("--work-dir", type=Path, help="Fresh output root; never overwrite a previous experiment")
    parser.add_argument("--clip-cache-dir", type=Path)
    parser.add_argument("--request-journal", type=Path, help="Single-host journal for an already reserved allocation")
    parser.add_argument("--reserved-max-calls", type=int)
    parser.add_argument("--max-rounds", type=int)
    parser.add_argument("--screenshot", type=Path, required=True)
    parser.add_argument("--grouping-json", type=Path, required=True)
    parser.add_argument("--grouping-image", type=Path, required=True)
    parser.add_argument("--uied-json", type=Path, required=True)
    parser.add_argument("--uied-image", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = args.config.resolve().parents[1]
    config = load_config(args.config)
    if args.method:
        config["method_variant"] = args.method
    if args.work_dir is not None:
        config["paths"]["work_dir"] = str(args.work_dir.resolve())
    if args.clip_cache_dir is not None:
        config["render"]["clip_cache_dir"] = str(args.clip_cache_dir.resolve())
    if args.max_rounds is not None:
        config["render"]["max_rounds"] = args.max_rounds
    if (args.request_journal is None) != (args.reserved_max_calls is None):
        raise SystemExit("--request-journal and --reserved-max-calls must be supplied together")
    if args.request_journal is not None:
        config["model"]["request_journal"] = str(args.request_journal.resolve())
        config["model"]["reserved_max_calls"] = args.reserved_max_calls
    pipeline = UniUIPipeline(config, root)
    sample = Sample(
        sample_id=safe_sample_id(args.sample_id),
        screenshot=args.screenshot,
        grouping_json=args.grouping_json,
        grouping_image=args.grouping_image,
        uied_json=args.uied_json,
        uied_image=args.uied_image,
    )
    output = pipeline.run(sample, args.target)
    print(output)


if __name__ == "__main__":
    main()
