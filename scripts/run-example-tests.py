#!/usr/bin/env python3
"""Run the NUnit tests that the skills publish, inside a real Unity project.

Copies the C# examples of every skill that contains a [Test] or [UnityTest] into
Assets/SkillExamples of a throwaway project, runs them in Play Mode with -batchmode, prints the
failures and deletes the folder again. Run check-csharp.py first: this script assumes the examples
compile. Never point --project at a real game project.

  python scripts/run-example-tests.py --editor "<.../Hub/Editor/6000.3.9f1/Editor>" --project <path>
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("check_csharp", HERE / "check-csharp.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

ASMDEF = {
    "name": "SkillExamples",
    "references": ["UnityEngine.TestRunner", "UnityEditor.TestRunner", "Unity.InputSystem", "Unity.Mathematics",
                   "Unity.Collections", "Unity.Burst", "Unity.Cinemachine", "Unity.Addressables",
                   "Unity.ResourceManager", "Unity.AI.Navigation", "Unity.TextMeshPro", "UnityEngine.UI",
                   "Unity.RenderPipelines.Core.Runtime", "Unity.RenderPipelines.Universal.Runtime",
                   "Unity.Localization", "Unity.Timeline", "Unity.2D.Tilemap.Extras"],
    "overrideReferences": True,
    "precompiledReferences": ["nunit.framework.dll", "Newtonsoft.Json.dll"],
    "defineConstraints": ["UNITY_INCLUDE_TESTS"],
    "autoReferenced": False,
    "allowUnsafeCode": True,
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--editor", type=Path, required=True, help="the Editor folder that holds Data/")
    parser.add_argument("--project", type=Path, required=True, help="a throwaway project")
    parser.add_argument("--only", default="", help="only skills whose path contains this text")
    parser.add_argument("--keep", action="store_true", help="leave Assets/SkillExamples in the project")
    args = parser.parse_args()

    by_skill: dict[Path, list] = {}
    for md, n, line, code in check.blocks():
        skill = next(p for p in md.parents if (p / "SKILL.md").is_file())
        if args.only in skill.as_posix():
            by_skill.setdefault(skill, []).append((md, n, line, code))
    tested = {s: b for s, b in by_skill.items() if any("[Test]" in c or "[UnityTest]" in c for *_, c in b)}
    if not tested:
        print("No skill with tests matches.")
        return 2

    target = args.project / "Assets" / "SkillExamples"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    (target / "SkillExamples.asmdef").write_text(json.dumps(ASMDEF, indent=2), encoding="utf-8")
    if check.STUBS.is_dir():
        for stub in check.STUBS.glob("*.cs"):
            shutil.copy(stub, target / f"Stub_{stub.name}")
    for skill, items in tested.items():
        for md, n, line, code in items:
            name = check.identifier(md.relative_to(check.ROOT).as_posix())
            (target / f"{name}_{n}.cs").write_text(check.to_source(md, n, line, code), encoding="utf-8")

    results, log = args.project / "example-tests.xml", args.project / "example-tests.log"
    results.unlink(missing_ok=True)
    editor = args.editor / ("Unity.exe" if sys.platform == "win32" else "Unity")
    subprocess.run([str(editor), "-batchmode", "-projectPath", str(args.project), "-runTests",
                    "-testPlatform", "PlayMode", "-assemblyNames", "SkillExamples",
                    "-testResults", str(results), "-logFile", str(log)], check=False)
    if not args.keep:
        shutil.rmtree(target, ignore_errors=True)
        (target.parent / "SkillExamples.meta").unlink(missing_ok=True)
    if not results.is_file():
        errors = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if "error CS" in l]
        print("\n".join(sorted(set(errors))[:40]) or f"Unity wrote no results; see {log}")
        return 1
    root = ET.parse(results).getroot()
    for case in root.iter("test-case"):
        if case.get("result") != "Passed":
            message = (case.findtext("failure/message") or case.findtext("reason/message") or "").strip()
            print(f"{case.get('result')}: {case.get('fullname')}\n    {message}")
    print(f"{root.get('passed')} passed, {root.get('failed')} failed, {root.get('skipped')} skipped "
          f"in {len(tested)} skill(s).")
    return 0 if root.get("failed") == "0" and int(root.get("passed", 0)) > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
