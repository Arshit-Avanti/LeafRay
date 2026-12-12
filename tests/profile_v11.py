"""Profile the local, explicit synthetic reference made by fixture_v11."""
import json
from pathlib import Path
import sys
from leafray_stack.autonomous.footage_intelligence import analyze_project_footage
from leafray_stack.autonomous.reference_style import profile


def extract(root):
    report = analyze_project_footage(assets=[dict(asset_id="synthetic-reference", asset_kind="video",
        path=root/"reference.mp4", duration_seconds=15, has_audio=True)], scratch_dir=root/"profile-analysis")
    data = profile(report.clips[0])
    (root/"style.json").write_text(json.dumps(data, indent=2))
    print(data["rhythm"],data["type_zone_votes"],data["dynamics"])


if __name__ == "__main__":
    extract(Path(sys.argv[1]))
