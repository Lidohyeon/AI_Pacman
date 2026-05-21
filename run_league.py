#!/usr/bin/env python3
"""Run a small Capture-the-Flag league against frozen opponent teams."""

import argparse
import contextlib
import csv
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time


DEFAULT_OPPONENT_DIR = "frozenTeams"
DEFAULT_JSONL = "league_results.jsonl"
DEFAULT_CSV = "league_results.csv"


def split_csv(value):
  return [item.strip() for item in value.split(",") if item.strip()]


def normalize_layouts(value):
  layouts = []
  for layout in split_csv(value):
    if layout == "default":
      layouts.append("defaultCapture")
    else:
      layouts.append(layout)
  return layouts


def materialize_layout(layout_name, temp_dir):
  if not re.match(r"^RANDOM\d+$", layout_name):
    return layout_name

  import mazeGenerator

  seed = int(layout_name[6:])
  original_randint = mazeGenerator.random.randint

  def randint_int_bounds(left, right):
    return original_randint(int(left), int(right))

  mazeGenerator.random.randint = randint_int_bounds
  try:
    with open(os.devnull, "w") as devnull:
      with contextlib.redirect_stdout(devnull):
        layout_text = mazeGenerator.generateMaze(seed)
  finally:
    mazeGenerator.random.randint = original_randint

  path = os.path.join(temp_dir, layout_name + "_capture.lay")
  with open(path, "w") as handle:
    handle.write(layout_text)
  return path


def strip_py(path):
  return path[:-3] if path.endswith(".py") else path


def team_label(path):
  return os.path.basename(strip_py(path))


def discover_opponents(value):
  if not value:
    pattern = os.path.join(DEFAULT_OPPONENT_DIR, "frozen_*.py")
    files = sorted(glob.glob(pattern))
    return [strip_py(path) for path in files]

  opponents = []
  for item in split_csv(value):
    if os.path.isdir(item):
      pattern = os.path.join(item, "frozen_*.py")
      opponents.extend(strip_py(path) for path in sorted(glob.glob(pattern)))
    else:
      opponents.append(strip_py(item))
  return opponents


def parse_count(line):
  match = re.search(r"(\d+)\s*/\s*(\d+)", line)
  if not match:
    return None
  return int(match.group(1)), int(match.group(2))


def parse_scores(line):
  _, raw_scores = line.split(":", 1)
  scores = []
  for part in raw_scores.split(","):
    part = part.strip()
    if part:
      scores.append(int(part))
  return scores


def parse_output(output):
  record = []
  scores = []
  red_wins = None
  blue_wins = None
  total_games = None

  for line in output.splitlines():
    line = line.strip()
    if line.startswith("Scores:"):
      scores = parse_scores(line)
    elif line.startswith("Record:"):
      _, raw_record = line.split(":", 1)
      record = [part.strip() for part in raw_record.split(",") if part.strip()]
    elif line.startswith("Red Win Rate:"):
      parsed = parse_count(line)
      if parsed:
        red_wins, total_games = parsed
    elif line.startswith("Blue Win Rate:"):
      parsed = parse_count(line)
      if parsed:
        blue_wins, total_games = parsed

  if not record:
    for line in output.splitlines():
      if "The Red team wins by" in line:
        record.append("Red")
        match = re.search(r"wins by (\d+) points", line)
        scores.append(int(match.group(1)) if match else 1)
      elif "The Blue team wins by" in line:
        record.append("Blue")
        match = re.search(r"wins by (\d+) points", line)
        scores.append(-int(match.group(1)) if match else -1)
      elif "Tie game!" in line:
        record.append("Tie")
        scores.append(0)

  if red_wins is None:
    red_wins = sum(1 for result in record if result == "Red")
  if blue_wins is None:
    blue_wins = sum(1 for result in record if result == "Blue")
  ties = sum(1 for result in record if result == "Tie")
  if total_games is None:
    total_games = len(record)

  avg_score = sum(scores) / float(len(scores)) if scores else 0.0
  return {
    "scores_red": scores,
    "record": record,
    "red_wins": red_wins,
    "blue_wins": blue_wins,
    "ties": ties,
    "games_observed": total_games,
    "avg_score_red": avg_score,
  }


def replay_snapshot():
  return set(glob.glob(os.path.join("replay", "*.replay")))


def cleanup_new_replays(before):
  after = replay_snapshot()
  for path in sorted(after - before):
    try:
      os.remove(path)
    except OSError:
      pass


def run_match(args, red, blue, layout, capture_layout, team_role, opponent):
  command = [
    args.python,
    "capture.py",
    "-r",
    red,
    "-b",
    blue,
    "-q",
    "-n",
    str(args.games),
    "-l",
    capture_layout,
    "-i",
    str(args.time),
    "--red-name",
    team_label(red),
    "--blue-name",
    team_label(blue),
  ]
  if args.fix_seed:
    command.append("-f")

  before_replays = replay_snapshot()
  started = time.time()
  proc = subprocess.run(
    command,
    cwd=args.cwd,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
  )
  duration = time.time() - started
  if not args.keep_replays:
    cleanup_new_replays(before_replays)

  parsed = parse_output(proc.stdout)
  team_is_red = team_role == "red"
  team_wins = parsed["red_wins"] if team_is_red else parsed["blue_wins"]
  team_losses = parsed["blue_wins"] if team_is_red else parsed["red_wins"]
  scores_team = (
    parsed["scores_red"] if team_is_red
    else [-score for score in parsed["scores_red"]]
  )
  games_observed = parsed["games_observed"]
  if proc.returncode == 0 and games_observed == 0:
    games_observed = args.games

  return {
    "timestamp": dt.datetime.now().isoformat(timespec="seconds"),
    "team": args.team,
    "opponent": opponent,
    "opponent_label": team_label(opponent),
    "layout": layout,
    "capture_layout": capture_layout,
    "role": team_role,
    "games_requested": args.games,
    "games_observed": games_observed,
    "red": red,
    "blue": blue,
    "red_wins": parsed["red_wins"],
    "blue_wins": parsed["blue_wins"],
    "ties": parsed["ties"],
    "team_wins": team_wins,
    "team_losses": team_losses,
    "team_ties": parsed["ties"],
    "team_win_rate": team_wins / float(games_observed) if games_observed else 0.0,
    "team_loss_rate": team_losses / float(games_observed) if games_observed else 0.0,
    "tie_rate": parsed["ties"] / float(games_observed) if games_observed else 0.0,
    "avg_score_red": parsed["avg_score_red"],
    "avg_score_team": (
      parsed["avg_score_red"] if team_is_red else -parsed["avg_score_red"]
    ),
    "scores_red": parsed["scores_red"],
    "scores_team": scores_team,
    "record": parsed["record"],
    "returncode": proc.returncode,
    "duration_sec": round(duration, 3),
    "command": command,
    "stderr": proc.stderr.strip(),
  }


def write_jsonl(path, rows):
  if not path:
    return
  with open(path, "w") as handle:
    for row in rows:
      handle.write(json.dumps(row, sort_keys=True) + "\n")


def write_csv(path, rows):
  if not path or not rows:
    return
  fieldnames = [
    "timestamp",
    "team",
    "opponent_label",
    "layout",
    "role",
    "games_requested",
    "games_observed",
    "team_wins",
    "team_losses",
    "team_ties",
    "team_win_rate",
    "team_loss_rate",
    "tie_rate",
    "avg_score_team",
    "returncode",
    "duration_sec",
  ]
  with open(path, "w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
      writer.writerow({field: row[field] for field in fieldnames})


def summarize(rows):
  summary = {}
  for row in rows:
    key = row["opponent_label"]
    item = summary.setdefault(key, {
      "games": 0,
      "wins": 0,
      "losses": 0,
      "ties": 0,
      "score_sum": 0.0,
      "worst": None,
    })
    item["games"] += row["games_observed"]
    item["wins"] += row["team_wins"]
    item["losses"] += row["team_losses"]
    item["ties"] += row["team_ties"]
    item["score_sum"] += row["avg_score_team"] * row["games_observed"]
    if item["worst"] is None or row["team_win_rate"] < item["worst"]["team_win_rate"]:
      item["worst"] = row
  return summary


def print_rows(rows):
  print("opponent,layout,role,wins,losses,ties,win_rate,avg_score")
  for row in rows:
    print(
      "{},{},{},{},{},{},{:.2f},{:.2f}".format(
        row["opponent_label"],
        row["layout"],
        row["role"],
        row["team_wins"],
        row["team_losses"],
        row["team_ties"],
        row["team_win_rate"],
        row["avg_score_team"],
      )
    )

  print("\nSummary by opponent")
  for opponent, item in sorted(summarize(rows).items()):
    games = item["games"]
    win_rate = item["wins"] / float(games) if games else 0.0
    tie_rate = item["ties"] / float(games) if games else 0.0
    avg_score = item["score_sum"] / float(games) if games else 0.0
    worst = item["worst"]
    print(
      "{}: games={}, wins={}, losses={}, ties={}, win_rate={:.2f}, "
      "tie_rate={:.2f}, avg_score={:.2f}, worst={} {} {:.2f}".format(
        opponent,
        games,
        item["wins"],
        item["losses"],
        item["ties"],
        win_rate,
        tie_rate,
        avg_score,
        worst["layout"],
        worst["role"],
        worst["team_win_rate"],
      )
    )


def parse_args(argv):
  parser = argparse.ArgumentParser(
    description="Run myTeam against frozen opponent teams and collect results."
  )
  parser.add_argument("--team", default="myTeam",
                      help="Team under test, without .py suffix if desired.")
  parser.add_argument("--opponents", default=None,
                      help="Comma-separated teams or directories. Defaults to frozenTeams.")
  parser.add_argument("--layouts", default="defaultCapture",
                      help="Comma-separated layouts, e.g. defaultCapture,RANDOM1.")
  parser.add_argument("--games", type=int, default=5,
                      help="Games per opponent/layout/role pairing.")
  parser.add_argument("--time", type=int, default=3000,
                      help="Move limit passed to capture.py -i.")
  parser.add_argument("--roles", choices=["both", "red", "blue"], default="both",
                      help="Run team as red, blue, or both.")
  parser.add_argument("--jsonl", default=DEFAULT_JSONL,
                      help="JSONL output path. Use empty string to disable.")
  parser.add_argument("--csv", default=DEFAULT_CSV,
                      help="CSV output path. Use empty string to disable.")
  parser.add_argument("--python", default=sys.executable,
                      help="Python executable used to run capture.py.")
  parser.add_argument("--cwd", default=os.getcwd(),
                      help="Working directory containing capture.py.")
  parser.add_argument("--fix-seed", action="store_true",
                      help="Pass -f to capture.py.")
  parser.add_argument("--keep-replays", action="store_true",
                      help="Keep replay files generated by capture.py.")
  return parser.parse_args(argv)


def main(argv):
  args = parse_args(argv)
  opponents = discover_opponents(args.opponents)
  layouts = normalize_layouts(args.layouts)
  roles = ["red", "blue"] if args.roles == "both" else [args.roles]

  rows = []
  temp_layout_dir = tempfile.mkdtemp(prefix="project3_league_layouts_")
  try:
    layout_pairs = [
      (layout, materialize_layout(layout, temp_layout_dir))
      for layout in layouts
    ]
    for opponent in opponents:
      if strip_py(opponent) == strip_py(args.team):
        continue
      for layout, capture_layout in layout_pairs:
        for role in roles:
          if role == "red":
            red, blue = args.team, opponent
          else:
            red, blue = opponent, args.team
          row = run_match(args, red, blue, layout, capture_layout, role, opponent)
          rows.append(row)
          print(
            "done opponent={} layout={} role={} win_rate={:.2f} avg_score={:.2f}".format(
              row["opponent_label"], layout, role,
              row["team_win_rate"], row["avg_score_team"])
          )
  finally:
    shutil.rmtree(temp_layout_dir, ignore_errors=True)

  write_jsonl(args.jsonl, rows)
  write_csv(args.csv, rows)
  print()
  print_rows(rows)
  if args.jsonl:
    print("\nWrote JSONL:", args.jsonl)
  if args.csv:
    print("Wrote CSV:", args.csv)
  return 0 if all(row["returncode"] == 0 for row in rows) else 1


if __name__ == "__main__":
  raise SystemExit(main(sys.argv[1:]))
