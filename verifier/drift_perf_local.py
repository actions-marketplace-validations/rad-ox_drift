#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Non-TCB local measurement companion for a single absolute release budget."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any


def json_bytes(doc: dict[str, Any]) -> bytes:
    return (json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False) + "\n").encode()


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def measurement_inputs(args: argparse.Namespace) -> tuple[dict, dict, dict, str, str]:
    workload_ref = digest(json_bytes({"argv": args.cmd, "schema": "drift.performance-workload/1"}))
    attrs = {
        "arch": platform.machine() or "unknown",
        "os": platform.system(),
        "kernel": platform.release(),
        "python": platform.python_version(),
        "cpus": str(len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()),
    }
    cpu = args.metric == "cpu_time_ns"
    protocol = {
        "schema": "drift.performance-protocol/1",
        "workload_ref": workload_ref,
        "adapter_ref": digest(Path(__file__).read_bytes()),
        "aggregation": "max_observed" if cpu else "p99",
        "confidence_method": "direct_observed" if cpu else "binomial_exact",
        "environment_keys": sorted(attrs),
        "error_policy": "fail_run",
        "min_runs": args.runs,
        "min_samples": args.runs,
        "sampling_unit": "process",
        "warmup_runs": args.warmup,
    }
    environment = {"schema": "drift.performance-environment/1", "attributes": attrs}
    refs = {
        "workload_ref": workload_ref,
        "protocol_ref": digest(json_bytes(protocol)),
        "environment_ref": digest(json_bytes(environment)),
    }
    return refs, protocol, environment, args.metric if cpu else "cold_start", "observed" if cpu else "statistical"


def clock(metric: str) -> int:
    if metric == "wall_time_ns":
        return time.perf_counter_ns()
    import resource

    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round(usage.ru_utime * 1_000_000_000) + round(usage.ru_stime * 1_000_000_000)


def sample(args: argparse.Namespace) -> list[int]:
    samples = []
    for i in range(args.warmup + args.runs):
        start = clock(args.metric)
        subprocess.run(args.cmd, stdin=subprocess.DEVNULL, stdout=sys.stderr, check=True)
        elapsed = clock(args.metric) - start
        if not 0 <= elapsed <= (1 << 53) - 1:
            raise ValueError(f"{args.metric} sample outside the verifier's exact integer range")
        if i >= args.warmup:
            samples.append(elapsed)
    return sorted(samples)


def percentile(samples: list[int], percent: int) -> int:
    return samples[(len(samples) * percent + 99) // 100 - 1]


def budget_result(samples: list[int], entry: dict, budget: dict, metric: str) -> dict:
    result = {
        "budget": entry["budget"], "requirement_ref": entry["requirement_ref"], "case": budget["case"],
        "metric": metric, "unit": "ns", "aggregation": budget["aggregation"], "evidence": budget["evidence"],
        "estimate": samples[-1], "sample_count": len(samples), "run_count": len(samples), "failed_requests": 0,
    }
    if metric == "cold_start":
        # For independent runs, P(max >= population p99) is at least 1 - .99**n.
        confidence = min(-math.expm1(len(samples) * math.log(0.99)), math.nextafter(1.0, 0.0))
        result.update(estimate=percentile(samples, 99),
                      interval={"lower": 0, "upper": samples[-1], "confidence": confidence})
    return result


def write_atomic(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stage:
        staged = Path(stage.name)
        try:
            stage.write(data)
            stage.close()
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def publish(args: argparse.Namespace, refs: dict, protocol: dict, environment: dict, metric: str, evidence: str) -> dict:
    view = json.loads(args.view.read_bytes())
    budgets = view["budgets"]
    if set(budgets) != {args.budget}:
        raise ValueError("the resolved view must declare exactly the selected budget")
    budget = budgets[args.budget]
    required = {**refs, "metric": metric, "unit": "ns", "aggregation": protocol["aggregation"],
                "evidence": evidence, "op": "le", "enforce": "release"}
    for key, expected in required.items():
        if budget.get(key) != expected:
            raise ValueError(f"budget {key} must be {expected!r}; use --print-refs with the same settings")
    if "baseline_ref" in budget:
        raise ValueError("relative regression budgets require a separate baseline collector")
    for name in (view["id"], args.budget, budget["case"]):
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError(f"invalid contract, budget or case id: {name!r}")
    if not re.fullmatch(r"(?:dr1|dr2b):sha256:[0-9a-f]{64}", view["digest"]):
        raise ValueError("expected a full resolved behavior digest")
    if not re.fullmatch(r"(?:dr1|dr2r):sha256:[0-9a-f]{64}", budget["requirement_ref"]):
        raise ValueError("expected a full requirement digest")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", args.subject_artifact):
        raise ValueError("--subject-artifact must be a full sha256 digest")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", args.subject_tree):
        raise ValueError("--subject-tree must be a lowercase Git tree hash")
    entry = {"contract": view["id"], "budget": args.budget, "requirement_ref": budget["requirement_ref"]}
    subject = {"artifact_ref": args.subject_artifact, "source_tree": args.subject_tree}
    run = {"run_id": args.run_id or uuid.uuid4().hex, "subject": subject}
    samples = sample(args)
    result = budget_result(samples, entry, budget, metric)
    receipt = {
        **run, **refs, "schema": "drift.performance-receipt/1", "run_status": "passed",
        "contract": entry["contract"], "contract_ref": view["digest"],
        "adapter_ref": protocol["adapter_ref"], "environment_observed": environment["attributes"],
        "results": [result],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    objects = {}
    for kind, doc in (("protocol", protocol), ("environment", environment), ("receipt", receipt)):
        data = json_bytes(doc)
        ref = digest(data)
        name = f"drift-perf-{kind}-{ref.removeprefix('sha256:')}.json"
        objects[kind] = (ref, name, data)
    if args.out.name in {name for _, name, _ in objects.values()}:
        raise ValueError("--out collides with a bundle sidecar")
    for _, name, data in objects.values():
        write_atomic(args.out.parent / name, data)
    rec_ref, rec_name, _ = objects.pop("receipt")
    write_atomic(args.out, json_bytes({
        **run, "schema": "drift.performance-run/1", "expected_budgets": [entry],
        "objects": {ref: name for ref, name, _ in objects.values()},
        "receipts": [{"path": rec_name, "digest": rec_ref}],
    }))
    return {"manifest": str(args.out), "run_id": run["run_id"], "metric": args.metric,
            "median_ns": statistics.median(samples), "p95_ns": percentile(samples, 95)}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=("First run --print-refs to pin workload, protocol and environment in the contract. "
                "Then pass its resolved JSON view (drift show --as json) and independently pinned subject. "
                "Workload identity covers argv, not mutable inputs. CPU measures POSIX child user+system time, "
                "including descendants reaped and charged to the child. Wall time maps to cold_start/p99 "
                "for fresh processes (launch through exit, not readiness). Its binomial confidence assumes "
                "independent samples and is only about 4.9% at 5 runs. Local timings are not controlled CI evidence."),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="performance-run manifest path")
    mode.add_argument("--print-refs", action="store_true", help="print pins without running the workload")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=0, help="successful unmeasured invocations before sampling")
    parser.add_argument("--metric", choices=("cpu_time_ns", "wall_time_ns"), required=True)
    parser.add_argument("--view", type=Path, help="resolved contract JSON")
    parser.add_argument("--budget", help="id of the release budget in --view")
    parser.add_argument("--subject-artifact")
    parser.add_argument("--subject-tree")
    parser.add_argument("--run-id")
    parser.add_argument("--cmd", nargs=argparse.REMAINDER, required=True, help="argv to execute; put this option last")
    args = parser.parse_args()
    if not args.cmd or not args.cmd[0] or args.runs < 1 or args.warmup < 0:
        parser.error("--cmd must not be empty, --runs must be positive and --warmup nonnegative")
    if args.out and not all((args.view, args.budget, args.subject_artifact, args.subject_tree)):
        parser.error("--out requires --view, --budget, --subject-artifact and --subject-tree")
    if args.run_id is not None and not args.run_id.strip():
        parser.error("--run-id must not be blank")
    try:
        inputs = measurement_inputs(args)
        summary = inputs[0] if args.print_refs else publish(args, *inputs)
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.CalledProcessError) as exc:
        print(f"drift_perf_local: {exc}", file=sys.stderr)
        return 1
    print(json_bytes(summary).decode(), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
