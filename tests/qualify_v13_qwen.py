"""Offline, synthetic, sequential. No server, arbitrary paths, model downloads or media."""
import argparse
import json
from typing import Literal
from zipfile import BadZipFile

from pydantic import BaseModel, ConfigDict

from leafray_stack.autonomous import local_inference as local


class Answer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    color: Literal["red", "blue", "green"]


def probe(layers, vision, *, threads=4, batch=256, context=2048):
    engine = "llama-vulkan" if layers else "llama"
    with local._slot("llama") as (folder, limit), local._verified(engine, text_only=not vision) as runtime:
        exe, models = runtime
        if vision:
            from PySide6.QtGui import QImage
            image = QImage(448, 252, QImage.Format_RGB888)
            image.fill(0xff0000ff)
            if not image.save(str(folder / "proxy.png")):
                raise ValueError("Synthetic proxy failed")
            prompt = "What color fills the image?"
            expected = "blue"
        else:
            prompt = "A red car passes a green bus. Which color is the bus?"
            expected = "green"
        args = local._qwen_args(models, Answer.model_json_schema(), prompt, layers=layers,
                                 threads=threads, batch=batch, context=context)
        stats = local._run(exe, args, folder, limit, 150, benchmark=True)
        raw = (folder / "result.txt").read_bytes()
        try:
            answer = Answer.model_validate_json(raw)
            stats.update(valid_json=True, correct=answer.color == expected)
        except ValueError:
            stats.update(valid_json=False, correct=False)
        offloaded, total = stats.get("offloaded", 0), stats.get("total_layers", 0)
        confirmed = offloaded == 0 if not layers else (
            offloaded == total > 0 if layers == 99 else offloaded == layers < total)
        stats["passed"] = bool(confirmed and stats["correct"] and stats.get("prompt_tps") and
                               stats.get("generation_tps") and stats.get("load_ms") and
                               stats["minimum_available_mib"] >= 1536 and stats["max_poll_lag_ms"] < 500)
        return stats


def qualify(*, full=False, tune=False):
    stages = [(0, 4, 256, 2048)]
    if tune:
        stages.extend([(0, 6, 256, 2048), (0, 4, 512, 1024)])
    stages.append((4, 4, 256, 2048))
    if full:
        stages.extend([(12, 4, 256, 2048), (99, 4, 256, 2048)])
    for layers, threads, batch, context in stages:
        for vision in (False, True):
            row = dict(layers=layers, vision=vision, threads=threads, batch=batch, context=context,
                       available_mib=round(local.available_memory_bytes()/2**20))
            try:
                row.update(probe(layers, vision, threads=threads, batch=batch, context=context))
            except (MemoryError, ImportError, OSError, RuntimeError, ValueError, BadZipFile,
                    local.WorkerError) as exc:
                row.update(passed=False, blocked=type(exc).__name__)
            yield row
            if not row["passed"]:
                return


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true", help="Enable synthetic inference")
    parser.add_argument("--full", action="store_true", help="Escalate only after partial probes pass")
    parser.add_argument("--tune", action="store_true", help="Additional CPU configurations")
    args = parser.parse_args()
    if args.run:
        for result in qualify(full=args.full, tune=args.tune):
            print(json.dumps(result), flush=True)
            if not result["passed"]:
                raise SystemExit(1)
    else:
        available = local.available_memory_bytes()
        print(json.dumps(dict(available_mib=available//2**20, required_mib=9216,
                              cpu_archive=(local.ROOT/"llama.zip").is_file(),
                              vulkan_archive=(local.ROOT/"llama-vulkan.zip").is_file())))
