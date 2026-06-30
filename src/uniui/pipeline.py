from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .dsl import attach_children_by_id, extract_code_from_markdown, extract_json_from_markdown, find_nodes_with_empty_children
from .io_utils import encode_image, read_json, safe_sample_id, stringify_json, write_json, write_text
from .llm import RetryConfig, build_client, with_retries
from .messages import one_image_message, text_message, two_image_message
from .prompt_loader import PromptLoader
from .renderers.subprocess_renderer import CommandRenderer
from .scoring import ClipScorer


@dataclass(frozen=True)
class Sample:
    sample_id: str
    screenshot: Path
    grouping_json: Path
    grouping_image: Path
    uied_json: Path
    uied_image: Path


class UniUIPipeline:
    def __init__(self, config: dict[str, Any], root: Path) -> None:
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
        self.retry = RetryConfig(max_retries=model_cfg.get("max_retries", 5))

    def run(self, sample: Sample, target: str) -> Path:
        work_dir = self.root / self.config["paths"]["work_dir"] / sample.sample_id
        work_dir.mkdir(parents=True, exist_ok=True)

        dsl = self.synthesize_dsl(sample, work_dir)
        code_path = self.generate_code(sample, dsl, target, work_dir)

        render_cfg = self.config["render"]
        max_rounds = int(render_cfg.get("max_rounds", 0))
        command = render_cfg.get("commands", {}).get(target)
        if command:
            code_path = self.refine_with_rendering(sample, code_path, target, work_dir, command, max_rounds)

        return code_path

    def synthesize_dsl(self, sample: Sample, work_dir: Path) -> dict[str, Any]:
        dsl_spec = self.prompts.load(self.config["prompts"]["dsl_spec"])
        grouping = stringify_json(read_json(sample.grouping_json))
        shallow_prompt = self.prompts.render(
            self.config["prompts"]["shallow_dsl"],
            dsl_spec=dsl_spec,
            grouping_json=grouping,
        )
        shallow_text = with_retries(
            self.client,
            one_image_message(shallow_prompt, encode_image(sample.grouping_image)),
            json_format=True,
            retry=self.retry,
        )
        dsl = extract_json_from_markdown(shallow_text)
        write_json(work_dir / "shallow_dsl.json", dsl)

        atomic_components = stringify_json(read_json(sample.uied_json))
        for node in find_nodes_with_empty_children(dsl):
            local_prompt = self.prompts.render(
                self.config["prompts"]["local_dsl"],
                dsl_spec=dsl_spec,
                parent_dsl=stringify_json(node),
                atomic_components=atomic_components,
            )
            local_text = with_retries(
                self.client,
                one_image_message(local_prompt, encode_image(sample.uied_image)),
                json_format=True,
                retry=self.retry,
            )
            children = extract_json_from_markdown(local_text)
            dsl = attach_children_by_id(dsl, str(node["id"]), children)

        write_json(work_dir / "unified_dsl.json", dsl)
        return dsl

    def generate_code(self, sample: Sample, dsl: dict[str, Any], target: str, work_dir: Path) -> Path:
        prompt_path = self.config["prompts"]["codegen"][target]
        prompt = self.prompts.render(prompt_path, unified_dsl=stringify_json(dsl))
        response = with_retries(
            self.client,
            one_image_message(prompt, encode_image(sample.screenshot)),
            json_format=False,
            retry=self.retry,
        )
        code = extract_code_from_markdown(response, self.language_for_target(target))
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
        renderer = CommandRenderer(command_template)
        scorer = ClipScorer()
        best_code_path = code_path
        best_score = -1.0
        render_cfg = self.config["render"]

        for round_index in range(max_rounds):
            round_dir = work_dir / f"round_{round_index}"
            result = renderer.render(
                best_code_path,
                round_dir,
                width=int(render_cfg["width"]),
                height=int(render_cfg["height"]),
            )
            score = scorer.score(sample.screenshot, result.screenshot)
            if score > best_score:
                best_score = score
            if score >= float(render_cfg.get("success_clip_threshold", 1.0)):
                break

            report_prompt = self.prompts.load(self.config["prompts"]["defect_report"])
            defect_report = with_retries(
                self.client,
                two_image_message(report_prompt, encode_image(sample.screenshot), encode_image(result.screenshot)),
                json_format=False,
                retry=self.retry,
            )
            write_text(work_dir / f"round_{round_index}_defect_report.md", defect_report)

            refine_prompt = self.prompts.render(
                self.config["prompts"]["refinement"][target],
                current_code=best_code_path.read_text(encoding="utf-8"),
                defect_report=defect_report,
            )
            response = with_retries(
                self.client,
                text_message(refine_prompt),
                json_format=False,
                retry=self.retry,
            )
            next_code = extract_code_from_markdown(response, self.language_for_target(target))
            best_code_path = work_dir / f"round_{round_index + 1}.{self.extension_for_target(target)}"
            write_text(best_code_path, next_code)

        final_path = work_dir / f"final.{self.extension_for_target(target)}"
        write_text(final_path, best_code_path.read_text(encoding="utf-8"))
        return final_path

    @staticmethod
    def extension_for_target(target: str) -> str:
        return {"html": "html", "react_native": "tsx", "flutter": "dart", "arkts": "ets"}[target]

    @staticmethod
    def language_for_target(target: str) -> str:
        return {"html": "html", "react_native": "tsx", "flutter": "dart", "arkts": "ts"}[target]


def load_config(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the UniUI pipeline for one sample.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--sample-id", required=True)
    parser.add_argument("--target", choices=["html", "react_native", "flutter", "arkts"], required=True)
    parser.add_argument("--screenshot", type=Path, required=True)
    parser.add_argument("--grouping-json", type=Path, required=True)
    parser.add_argument("--grouping-image", type=Path, required=True)
    parser.add_argument("--uied-json", type=Path, required=True)
    parser.add_argument("--uied-image", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = args.config.resolve().parents[1]
    pipeline = UniUIPipeline(load_config(args.config), root)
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
