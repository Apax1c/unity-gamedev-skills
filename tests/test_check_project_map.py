"""End-to-end tests for the unity-project-map checker."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKER = ROOT / "skills" / "workflows" / "unity-project-map" / "scripts" / "check_project_map.py"

SOURCES = {
    "Assets/Scripts/Core/EventBus.cs": """namespace Game.Core
{
    public static class EventBus
    {
        public static void Push<T>(T message) { Handlers<T>.Raise?.Invoke(message); }
        public static void Subscribe<T>(System.Action<T> handler) { }
    }
    internal static class Handlers<T> { public static System.Action<T> Raise; }
    public readonly struct DoorOpened { public DoorOpened(int id) { } }
}
""",
    "Assets/Scripts/Core/Singleton.cs": """namespace Game.Core
{
    public abstract class Singleton<T> : UnityEngine.MonoBehaviour where T : Singleton<T>
    {
        public static T Instance { get; private set; }
    }
}
""",
    "Assets/Scripts/Audio/AudioService.cs": """using Game.Core;
namespace Game.Audio
{
    public enum SoundID { Hit, Pickup = 3 }

    public sealed class AudioService : Singleton<AudioService>
    {
        // public void PlaySfx(int id) was removed
        public void PlayAt(SoundID id, UnityEngine.Vector3 position) { }
    }
}
""",
    "Assets/Scripts/Old/Invoker.cs": """public class Invoker
{
    public void Invoke() { }
}
""",
}


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CHECKER), *args], capture_output=True, text=True, cwd=cwd)


class ProjectMapCheckerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.project = self.tmp / "Game"
        for relative, text in SOURCES.items():
            path = self.project / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        (self.project / "Assets" / "Prefabs").mkdir(parents=True)
        (self.project / "Assets" / "Prefabs" / "Enemy_Grunt.prefab").write_text("%YAML 1.1\n", encoding="utf-8")
        (self.project / "ProjectSettings").mkdir()
        (self.project / "ProjectSettings" / "TagManager.asset").write_text(
            "TagManager:\n  tags:\n  - Interactable\n  layers:\n  - Default\n  - PlayerGround\n", encoding="utf-8"
        )
        (self.project / "Packages").mkdir()
        (self.project / "Packages" / "manifest.json").write_text('{"dependencies": {}}', encoding="utf-8")
        (self.project / ".claude").mkdir()
        self.map = self.project / ".claude" / "unity-project-map.md"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, text: str, *extra: str) -> tuple[int, list[dict]]:
        self.map.write_text(text, encoding="utf-8")
        result = run(str(self.map), "--json", *extra)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        return result.returncode, json.loads(result.stdout)["issues"]

    def codes(self, issues: list[dict]) -> list[tuple[str, str]]:
        return [(i["code"], i["name"]) for i in issues]

    def test_true_map_is_clean(self) -> None:
        code, issues = self.check(
            "# Project map\n"
            "- Events: `EventBus.Push(new DoorOpened(id))` (`Assets/Scripts/Core/EventBus.cs:5`).\n"
            "- Audio: `AudioService.Instance.PlayAt(SoundID.Hit, pos)` in `Game.Audio.AudioService`.\n"
            "- Enemies spawn from `Enemy_Grunt.prefab` on layer `PlayerGround`; tag `Interactable`.\n"
            "- Tweens use PrimeTween, not DOTween.\n"
            "- Base class: `Singleton<T>` in `Singleton.cs`; prefabs in `Assets/Prefabs/`.\n"
        )
        self.assertEqual(issues, [])
        self.assertEqual(code, 0)

    def test_drifted_names_are_errors(self) -> None:
        code, issues = self.check(
            "- Sounds: `AudioService.Instance.PlaySfx(SfxType.Hit)`\n"
            "- States implement `IEnemyState`.\n"
            "- Tweens: `DOTween.To(...)`\n"
            "- Unknown enum value: `SoundID.Explosion`\n"
        )
        found = self.codes(issues)
        self.assertEqual(code, 1)
        self.assertIn(("unknown-member", "AudioService.Instance.PlaySfx"), found)
        self.assertIn(("unknown-symbol", "SfxType"), found)
        self.assertIn(("unknown-symbol", "IEnemyState"), found)
        self.assertIn(("unknown-symbol", "DOTween"), found)
        self.assertIn(("unknown-member", "SoundID.Explosion"), found)

    def test_member_of_another_type_is_a_warning(self) -> None:
        code, issues = self.check("- Raise events with `EventBus.Invoke(message)`.\n")
        self.assertEqual(self.codes(issues), [("member-elsewhere", "EventBus.Invoke")])
        self.assertIn("Invoker", issues[0]["message"])
        self.assertEqual(code, 0)

    def test_paths_and_line_numbers(self) -> None:
        code, issues = self.check(
            "- `Assets/Scripts/Core/EventBus.cs:400`\n"
            "- `Assets/Scripts/Gone.cs`\n"
            "- `Missing.prefab`\n"
            "- words like `UI/UX` and placeholders like `Assets/Levels/<Level>.prefab` are not paths\n"
        )
        found = self.codes(issues)
        self.assertEqual(code, 1)
        self.assertIn(("missing-file", "Assets/Scripts/Core/EventBus.cs:400"), found)
        self.assertIn(("missing-file", "Assets/Scripts/Gone.cs"), found)
        self.assertIn(("missing-file", "Missing.prefab"), found)
        self.assertEqual(len(found), 3)

    def test_code_blocks_and_ignores(self) -> None:
        code, issues = self.check(
            "```csharp\n"
            "public class NewFeature : Singleton<NewFeature>\n"
            "{\n"
            "    void Start() { EventBus.Push(new FeatureStarted()); LootFactory.Spawn(); }\n"
            "}\n"
            "```\n"
            "- `LegacyBus.Send` <!-- map-check: ignore -->\n"
            "- `OnEventName`\n",
            "--ignore", "OnEventName",
        )
        self.assertEqual(sorted(self.codes(issues)), [("unknown-symbol", "FeatureStarted"), ("unknown-symbol", "LootFactory")])
        self.assertEqual(code, 1)

    def test_folder_of_notes_and_out_file(self) -> None:
        skills = self.project / ".claude" / "skills" / "feature"
        skills.mkdir(parents=True)
        (skills / "SKILL.md").write_text("Use `EventBus.Fire`.\n", encoding="utf-8")
        out = self.tmp / "report" / "map.txt"
        result = run(str(self.project / ".claude" / "skills"), "--project", str(self.project), "--out", str(out))
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown-member", out.read_text(encoding="utf-8"))
        self.assertIn("1 docs", result.stdout)

    def test_map_behind_commit(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        git = ["git", "-C", str(self.project), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-qm", "init"], check=True)
        head = subprocess.run([*git, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
        (self.project / "Assets" / "Scripts" / "Core" / "EventBus.cs").write_text("class EventBus {}\n", encoding="utf-8")
        _, issues = self.check(f"Mapped at commit {head.stdout.strip()} on 2026-12-16.\n")
        self.assertEqual(self.codes(issues), [("map-behind", head.stdout.strip())])

    def test_bad_arguments_exit_2(self) -> None:
        self.assertEqual(run(str(self.tmp / "nope.md")).returncode, 2)
        loose = self.tmp / "loose.md"
        loose.write_text("`X`\n", encoding="utf-8")
        self.assertEqual(run(str(loose)).returncode, 2)


if __name__ == "__main__":
    unittest.main()
