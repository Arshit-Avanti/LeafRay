import json
from pathlib import Path
import re
import unittest

REPO = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO / ".agents" / "skills"
EVAL_FIXTURE = REPO / "tests" / "skills_eval_fixture.json"

EXPECTED_SKILLS = {
    "leafray-engineering",
    "leafray-research",
    "leafray-mcp",
    "leafray-creative-direction",
    "leafray-design",
    "leafray-quality-assurance",
    "leafray-security",
    "leafray-zero-cost",
}

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ALLOWED_FRONTMATTER_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
BACKTICK_REF_RE = re.compile(r"`([A-Za-z0-9_./-]+\.(?:md|py|json|txt))`")


def parse_frontmatter(text: str) -> tuple[dict[str, object], str]:
    """Parse minimal YAML frontmatter from SKILL.md using stdlib only."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise AssertionError("SKILL.md must begin with '---'")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise AssertionError("SKILL.md frontmatter is missing closing '---'")

    data: dict[str, object] = {}
    current_map: str | None = None
    for line in lines[1:end_idx]:
        if not line.strip() or line.strip().startswith("#"):
            continue
        if line.startswith("  ") and current_map is not None:
            k, _, v = line.strip().partition(":")
            assert isinstance(data[current_map], dict)
            data[current_map][k.strip()] = v.strip().strip('"').strip("'")
            continue
        current_map = None
        if ":" not in line:
            raise AssertionError(f"Malformed frontmatter line: {line!r}")
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        if not val:
            data[key] = {}
            current_map = key
        else:
            data[key] = val.strip('"').strip("'")
    body = "\n".join(lines[end_idx + 1 :])
    return data, body


class SkillFoundationValidationTests(unittest.TestCase):
    def test_expected_skill_directories_exist(self):
        found = {p.name for p in SKILLS_DIR.iterdir() if p.is_dir()}
        self.assertEqual(found, EXPECTED_SKILLS)

    def test_frontmatter_metadata_and_progressive_disclosure(self):
        seen_names: set[str] = set()
        seen_descriptions: set[str] = set()
        for skill_dir in sorted(SKILLS_DIR.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"Missing SKILL.md in {skill_dir}")
            text = skill_md.read_text(encoding="utf-8")
            fm, body = parse_frontmatter(text)

            self.assertTrue(set(fm.keys()).issubset(ALLOWED_FRONTMATTER_KEYS), f"Unsupported keys in {skill_dir.name}")
            name = fm.get("name")
            desc = fm.get("description")
            self.assertIsInstance(name, str)
            self.assertIsInstance(desc, str)
            assert isinstance(name, str) and isinstance(desc, str)

            self.assertEqual(name, skill_dir.name)
            self.assertLessEqual(len(name), 64)
            self.assertRegex(name, NAME_RE)
            self.assertNotIn(name, seen_names)
            seen_names.add(name)

            self.assertTrue(20 <= len(desc) <= 1024, f"Description length out of bounds for {name}")
            self.assertNotIn(desc, seen_descriptions)
            seen_descriptions.add(desc)

            if "compatibility" in fm:
                self.assertIsInstance(fm["compatibility"], str)
                self.assertLessEqual(len(str(fm["compatibility"])), 500)

            # Progressive disclosure: keep SKILL.md concise (<= 100 lines)
            self.assertLessEqual(len(text.splitlines()), 100, f"SKILL.md too verbose for {name}")

            # Required core sections
            for required_heading in ("## Purpose", "## Activation & Boundaries", "## Workflow", "## Constraints"):
                self.assertIn(required_heading, body, f"Missing {required_heading} in {name}")

    def test_internal_and_repo_references_exist(self):
        for skill_dir in sorted(SKILLS_DIR.iterdir()):
            if not skill_dir.is_dir():
                continue
            text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
            for ref in BACKTICK_REF_RE.findall(text):
                if ref.startswith("references/"):
                    target = skill_dir / ref
                elif "/" in ref:
                    target = REPO / ref
                else:
                    target = REPO / ref
                self.assertTrue(target.exists(), f"Broken reference {ref!r} in {skill_dir.name}")

    def test_mcp_skill_does_not_advertise_planned_tools_as_operational(self):
        mcp_text = (SKILLS_DIR / "leafray-mcp" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Planned / NOT operational", mcp_text)
        self.assertIn("Disabled by default", mcp_text)

    def test_security_and_zero_cost_policies_consistent(self):
        sec_text = (SKILLS_DIR / "leafray-security" / "SKILL.md").read_text(encoding="utf-8")
        zc_text = (SKILLS_DIR / "leafray-zero-cost" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("SECURITY.md", sec_text)
        self.assertIn("D:\\LeafRayData", sec_text)
        self.assertIn("ZERO_COST_POLICY.md", zc_text)
        self.assertIn("₹0", zc_text)

    def test_evaluation_fixture_structure_and_coverage(self):
        fixture = json.loads(EVAL_FIXTURE.read_text(encoding="utf-8"))
        cases = fixture["cases"]
        self.assertGreaterEqual(len(cases), 16)
        categories = {c["category"] for c in cases}
        self.assertEqual(
            categories,
            {"positive", "negative", "ambiguous", "overlapping", "unavailable_functionality", "policy_conflict"},
        )
        covered_positive = set()
        for case in cases:
            for s in case["expected_skills"]:
                self.assertIn(s, EXPECTED_SKILLS)
            for s in case["excluded_skills"]:
                self.assertIn(s, EXPECTED_SKILLS)
            self.assertFalse(set(case["expected_skills"]) & set(case["excluded_skills"]))
            if case["category"] == "positive":
                covered_positive.update(case["expected_skills"])
        self.assertEqual(covered_positive, EXPECTED_SKILLS)
