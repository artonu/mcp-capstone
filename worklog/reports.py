"""Fills Jinja2 templates with worklog data and saves the report to a file.

Templates live in worklog/templates/*.md. Changing a template changes the
report style without any code change.
"""

import os
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

import db

TEMPLATES_DIR = Path(__file__).parent / "templates"
REPORTS_DIR = Path(
    os.environ.get("WORKLOG_REPORTS", Path(__file__).parent.parent / "reports")
)


def hours(minutes: int) -> str:
    """150 -> '2h 30m'."""
    h, m = divmod(int(minutes or 0), 60)
    return f"{h}h {m:02d}m"


env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    trim_blocks=True,
    lstrip_blocks=True,
    undefined=StrictUndefined,  # a typo in a template shows an error
)
env.filters["hours"] = hours


def list_templates() -> list[str]:
    return sorted(p.stem for p in TEMPLATES_DIR.glob("*.md"))


def check_template(name: str) -> str:
    name = (name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name) or name not in list_templates():
        raise ValueError(
            f"Template '{name}' not found. Available: {', '.join(list_templates())}."
        )
    return name


def template_source(name: str) -> str:
    return (TEMPLATES_DIR / f"{check_template(name)}.md").read_text(encoding="utf-8")


def generate(start_date: str, end_date: str, template: str, summary_text: str) -> dict:
    template = check_template(template)
    start_date, end_date = db.check_range(start_date, end_date)

    by_date = db.totals(start_date, end_date, "date")
    by_ticket = db.totals(start_date, end_date, "ticket")
    data = {
        "start_date": start_date,
        "end_date": end_date,
        "total_minutes": by_date["total_minutes"],
        "total_entries": by_date["total_entries"],
        "days_worked": len(by_date["groups"]),
        "by_date": by_date["groups"],
        "by_ticket": by_ticket["groups"],
        "logs": db.get_logs(start_date, end_date)["logs"],
        "summary": (summary_text or "").strip(),
    }
    content = env.get_template(f"{template}.md").render(**data)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    suffix = start_date if start_date == end_date else f"{start_date}_to_{end_date}"
    path = REPORTS_DIR / f"{template}_{suffix}.md"
    path.write_text(content, encoding="utf-8")

    return {
        "path": str(path.resolve()),
        "total_entries": data["total_entries"],
        "total_hours": hours(data["total_minutes"]),
        # Keep the tool result small; the full report is in the file.
        "content": content if len(content) <= 4000 else content[:4000] + "\n...(see file)",
    }
