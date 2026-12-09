#!/usr/bin/env python3

import argparse
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote


INDEX_FILES = {"index.md", "index.html"}


def git_records(repository, *args):
    output = subprocess.check_output(["git", "-C", repository, *args])
    return iter(os.fsdecode(output).split("\0")[:-1])


def remember_date(dates, relative_path, date):
    parts = relative_path.split("/")
    if parts[-1] in INDEX_FILES or any(part.startswith(".") for part in parts):
        return

    while relative_path:
        dates.setdefault(relative_path, date)
        relative_path = relative_path.rpartition("/")[0]


def publication_dates(repository):
    dates = {}
    publication_time = os.environ.get("OPENLUMI_PUBLICATION_TIME")
    if publication_time is None:
        publication_time = datetime.now(timezone.utc).timestamp()
    publication_time = int(publication_time)
    for entry in git_records(
        repository, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"
    ):
        remember_date(dates, entry[3:], publication_time)

    history = git_records(
        repository, "log", "--first-parent", "--diff-merges=first-parent",
        "--no-show-signature", "--no-renames", "--format=%x00%ct", "--name-only", "-z",
    )
    for entry in history:
        if not entry:
            date = int(next(history))
            first_path = True
        else:
            if first_path:
                entry = entry.removeprefix("\n")
                first_path = False
            remember_date(dates, entry, date)

    return dates


def format_date(epoch):
    if epoch is None:
        return ""

    date = datetime.fromtimestamp(epoch, timezone.utc)
    iso = date.strftime("%Y-%m-%dT%H:%M:%SZ")
    fallback = date.strftime("%Y-%m-%d %H:%M:%S UTC")
    return f'<time datetime="{iso}" data-epoch="{epoch}">{fallback}</time>'


def write_index(repository, directory, dates):
    relative = directory.relative_to(repository)
    breadcrumbs = ["[releases](/releases/)"]
    for depth, name in enumerate(relative.parts[:-1], start=1):
        parent = quote("/".join(relative.parts[:depth]))
        breadcrumbs.append(f"[{name}](/releases/{parent}/)")
    breadcrumbs.extend(relative.parts[-1:] or [""])
    heading = "# " + " / ".join(breadcrumbs)
    rows = ["---", "---", "", heading, "", "| Name | Size | Date |", "|:---|---:|---|"]
    if relative.parts:
        rows.append("| 📁 [..](../) | | |")

    entries = sorted(directory.iterdir(), key=lambda entry: (not entry.is_dir(), entry.name))
    for entry in entries:
        name = entry.name
        if name.startswith(".") or name in INDEX_FILES or entry.is_symlink():
            continue

        date = format_date(dates.get(entry.relative_to(repository).as_posix()))
        link = quote(name)
        if entry.is_dir():
            rows.append(f"| 📁 [{name}]({link}) | | {date} |")
        elif entry.is_file():
            size = subprocess.check_output(["du", "-h", entry], text=True).split("\t", 1)[0]
            rows.append(f"| 🗄️ [{name}](./{link}) | {size} | {date} |")

    (directory / "index.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (directory / "index.html").unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Generate OpenLumi release directory indexes.")
    parser.add_argument("repository", type=Path)
    repository = parser.parse_args().repository.resolve(strict=True)
    dates = publication_dates(repository)

    for directory, subdirectories, _ in os.walk(repository):
        subdirectories[:] = sorted(name for name in subdirectories if not name.startswith("."))
        write_index(repository, Path(directory), dates)


if __name__ == "__main__":
    main()
