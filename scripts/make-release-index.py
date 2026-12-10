#!/usr/bin/env python3

import argparse
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote


INDEX_FILES = {"index.md", "index.html"}
FILE_ROW = re.compile(r"\|\s*🗄️ \[.*\]\((\./[^)]*)\)\s*\|[^|]*\|\s*([^|]*?)\s*\|")
INDEX_TIME = re.compile(r'<time data-epoch="(-?\d+)">[^<]*</time>')


def git_records(repository, *args):
    output = subprocess.check_output(["git", "-C", repository, *args])
    return iter(os.fsdecode(output).split("\0")[:-1])


def publication_dates(repository):
    publication_time = os.environ.get("OPENLUMI_PUBLICATION_TIME")
    if publication_time is None:
        publication_time = datetime.now(timezone.utc).timestamp()
    publication_time = int(publication_time)
    status = git_records(
        repository, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"
    )
    pending_paths = {entry[3:] for entry in status}
    dates = dict.fromkeys(pending_paths, publication_time)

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
            dates.setdefault(entry, date)

    return dates, pending_paths


def read_index_dates(index):
    try:
        rows = index.read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, UnicodeDecodeError):
        return {}

    dates = {}
    for row in rows:
        match = FILE_ROW.fullmatch(row.strip())
        if match is None:
            continue

        link, value = match.groups()
        time_tag = INDEX_TIME.fullmatch(value)
        if time_tag is None:
            continue

        try:
            epoch = int(time_tag[1])
            datetime.fromtimestamp(epoch, timezone.utc)
        except (ValueError, OverflowError, OSError):
            continue
        dates[link] = epoch
    return dates


def format_date(epoch):
    if epoch is None:
        return ""

    date = datetime.fromtimestamp(epoch, timezone.utc)
    iso = date.strftime("%Y-%m-%dT%H:%M:%SZ")
    return f'<time data-epoch="{epoch}">{iso}</time>'


def write_index(repository, directory, dates, pending_paths):
    index = directory / "index.md"
    indexed_dates = read_index_dates(index)
    relative = directory.relative_to(repository)
    excluded_names = INDEX_FILES
    if not relative.parts:
        excluded_names = INDEX_FILES | {"_config.yml", "README.md", "search.json", "search.md"}
    breadcrumbs = ["[releases](/releases/)"]
    for depth, name in enumerate(relative.parts[:-1], start=1):
        parent = quote("/".join(relative.parts[:depth]))
        breadcrumbs.append(f"[{name}](/releases/{parent}/)")
    breadcrumbs.extend(relative.parts[-1:] or [""])
    heading = "# " + " / ".join(breadcrumbs)
    rows = [
        "---", "layout: default", "---", "", heading, "",
        "| Name | Size | Date |", "|:---|---:|---|",
    ]
    if relative.parts:
        rows.append("| 📁 [..](../) | | |")

    latest_epoch = None
    entries = sorted(directory.iterdir(), key=lambda entry: (not entry.is_dir(), entry.name))
    for entry in entries:
        name = entry.name
        if name.startswith(".") or name in excluded_names or entry.is_symlink():
            continue

        link = quote(name)
        if entry.is_dir():
            epoch = write_index(repository, entry, dates, pending_paths)
            rows.append(f"| 📁 [{name}]({link}) | | {format_date(epoch)} |")
        elif entry.is_file():
            path = entry.relative_to(repository).as_posix()
            link = f"./{link}"
            epoch = dates.get(path)
            if path not in pending_paths:
                epoch = indexed_dates.get(link, epoch)
            size = subprocess.check_output(["du", "-h", entry], text=True).split("\t", 1)[0]
            rows.append(f"| 🗄️ [{name}]({link}) | {size} | {format_date(epoch)} |")
        else:
            continue

        if epoch is not None and (latest_epoch is None or epoch > latest_epoch):
            latest_epoch = epoch

    index.write_text("\n".join(rows) + "\n", encoding="utf-8")
    (directory / "index.html").unlink(missing_ok=True)
    return latest_epoch


def main():
    parser = argparse.ArgumentParser(description="Generate OpenLumi release directory indexes.")
    parser.add_argument("repository", type=Path)
    repository = parser.parse_args().repository.resolve(strict=True)
    dates, pending_paths = publication_dates(repository)

    write_index(repository, repository, dates, pending_paths)


if __name__ == "__main__":
    main()
