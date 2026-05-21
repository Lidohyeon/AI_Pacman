#!/usr/bin/env python3
"""Analyze Capture replay files and summarize game events."""

import argparse
import csv
import glob
import json
import os
import pickle
import sys

from capture import GameState
from game import Actions, Directions
from util import manhattanDistance, nearestPoint


DEFAULT_JSONL = "replay_analysis.jsonl"
DEFAULT_CSV = "replay_analysis.csv"


def color_for_index(index):
  return "red" if index in (0, 2) else "blue"


def other_color(color):
  return "blue" if color == "red" else "red"


def score_for_color(score, color):
  return score if color == "red" else -score


def winner_from_score(score):
  if score > 0:
    return "red"
  if score < 0:
    return "blue"
  return "tie"


def team_color(red_name, blue_name, team):
  if not team:
    return None
  red_base = os.path.basename(red_name)
  blue_base = os.path.basename(blue_name)
  team_base = os.path.basename(team)
  if team in (red_name, red_base) or team_base == red_base:
    return "red"
  if team in (blue_name, blue_base) or team_base == blue_base:
    return "blue"
  return None


def new_stats():
  return {
    "food": 0,
    "capsules": 0,
    "stops": 0,
    "kill_score_events": 0,
    "pacman_deaths": 0,
    "carrying_deaths": 0,
    "carrying_lost": 0,
    "dead_end_entries": 0,
    "dead_end_deaths": 0,
    "enemy_return_conversion_deaths": 0,
    "late_deaths": 0,
    "border_loop_ticks": 0,
    "capsule_followup_food": 0,
    "capsule_followup_kills": 0,
    "capsule_followup_deaths": 0,
    "defense_food_lost": 0,
    "defense_response_count": 0,
    "defense_response_total": 0,
    "defense_response_max": 0,
    "defense_unresolved": 0,
  }


def legal_positions(walls):
  return [
    (x, y)
    for x in range(walls.width)
    for y in range(walls.height)
    if not walls[x][y]
  ]


def compute_dead_ends(walls):
  positions = legal_positions(walls)
  graph = {}
  for pos in positions:
    neighbors = [n for n in Actions.getLegalNeighbors(pos, walls) if n != pos]
    graph[pos] = neighbors

  depths = {}
  leaves = [pos for pos, neighbors in graph.items() if len(neighbors) <= 1]
  for leaf in leaves:
    prev = None
    cur = leaf
    depth = 1
    while cur in graph and cur not in depths and len(graph[cur]) <= 2:
      depths[cur] = depth
      nexts = [neighbor for neighbor in graph[cur] if neighbor != prev]
      if len(nexts) != 1:
        break
      prev, cur = cur, nexts[0]
      depth += 1
  return depths


def is_near_border(pos, width, limit=2):
  mid = width // 2
  return min(abs(pos[0] - mid), abs(pos[0] - (mid - 1))) <= limit


def confined_loop(recent):
  if len(recent) < 8:
    return False
  unique = set(recent[-8:])
  if len(unique) <= 2:
    return True
  if len(unique) <= 4:
    xs = [pos[0] for pos in unique]
    ys = [pos[1] for pos in unique]
    confined = (max(xs) - min(xs)) + (max(ys) - min(ys)) <= 4
    repeated = max(recent[-8:].count(pos) for pos in unique) >= 3
    return confined and repeated
  return False


def start_positions(state):
  return [
    nearestPoint(state.getAgentState(index).start.pos)
    for index in range(state.getNumAgents())
  ]


def resolve_defense_events(state, pending, stats, turn):
  for color, indices in (("red", (0, 2)), ("blue", (1, 3))):
    still_pending = []
    for event in pending[color]:
      target = event["pos"]
      responded = False
      for index in indices:
        agent_state = state.getAgentState(index)
        pos = agent_state.getPosition()
        if pos is None or agent_state.isPacman:
          continue
        if manhattanDistance(nearestPoint(pos), target) <= 2:
          responded = True
          break
      if responded:
        response_time = turn - event["turn"]
        stats[color]["defense_response_count"] += 1
        stats[color]["defense_response_total"] += response_time
        stats[color]["defense_response_max"] = max(
          stats[color]["defense_response_max"], response_time)
      else:
        still_pending.append(event)
    pending[color] = still_pending


def update_capsule_followups(active_capsules, event_color, key):
  for capsule_event in active_capsules[event_color]:
    capsule_event[key] += 1


def expire_capsules(active_capsules, stats, turn, window):
  for color in ("red", "blue"):
    remaining = []
    for event in active_capsules[color]:
      if turn - event["turn"] > window:
        stats[color]["capsule_followup_food"] += event["food"]
        stats[color]["capsule_followup_kills"] += event["kills"]
        stats[color]["capsule_followup_deaths"] += event["deaths"]
      else:
        remaining.append(event)
    active_capsules[color] = remaining


def flush_capsules(active_capsules, stats):
  for color in ("red", "blue"):
    for event in active_capsules[color]:
      stats[color]["capsule_followup_food"] += event["food"]
      stats[color]["capsule_followup_kills"] += event["kills"]
      stats[color]["capsule_followup_deaths"] += event["deaths"]
    active_capsules[color] = []


def was_enemy_return_conversion(before_states, after_state, dead_index, dead_pos):
  dead_color = color_for_index(dead_index)
  for index, before_agent in enumerate(before_states):
    if color_for_index(index) == dead_color:
      continue
    after_agent = after_state.getAgentState(index)
    after_pos = after_agent.getPosition()
    if after_pos is None:
      continue
    if before_agent.isPacman and not after_agent.isPacman:
      after_grid = nearestPoint(after_pos)
      if after_grid == dead_pos or manhattanDistance(after_grid, dead_pos) <= 1:
        return True
  return False


def analyze_replay(path, team=None, capsule_window=40):
  with open(path, "rb") as handle:
    replay = pickle.load(handle)

  state = GameState()
  state.initialize(replay["layout"], 4)
  state.data.timeleft = replay.get("length", 3000)

  red_name = replay.get("redTeamName", "red")
  blue_name = replay.get("blueTeamName", "blue")
  watched_color = team_color(red_name, blue_name, team)
  starts = start_positions(state)
  dead_ends = compute_dead_ends(state.getWalls())
  width = state.getWalls().width

  stats = {"red": new_stats(), "blue": new_stats()}
  recent_positions = {index: [] for index in range(state.getNumAgents())}
  pending_defense = {"red": [], "blue": []}
  active_capsules = {"red": [], "blue": []}
  events = []

  actions = replay.get("actions", [])
  for turn, (mover, action) in enumerate(actions):
    before = state
    before_states = [
      before.getAgentState(index)
      for index in range(before.getNumAgents())
    ]
    mover_color = color_for_index(mover)
    if action == Directions.STOP:
      stats[mover_color]["stops"] += 1

    state = state.generateSuccessor(mover, action)
    after_mover = state.getAgentState(mover)
    after_pos = after_mover.getPosition()
    if after_pos is not None:
      mover_grid = nearestPoint(after_pos)
      recent_positions[mover].append(mover_grid)
      if len(recent_positions[mover]) > 12:
        recent_positions[mover] = recent_positions[mover][-12:]
      if is_near_border(mover_grid, width) and confined_loop(recent_positions[mover]):
        stats[mover_color]["border_loop_ticks"] += 1
      if after_mover.isPacman and mover_grid in dead_ends:
        stats[mover_color]["dead_end_entries"] += 1

    food_eaten = state.data._foodEaten
    if food_eaten is not None:
      stats[mover_color]["food"] += 1
      defender = other_color(mover_color)
      stats[defender]["defense_food_lost"] += 1
      pending_defense[defender].append({
        "turn": turn,
        "pos": nearestPoint(food_eaten),
      })
      update_capsule_followups(active_capsules, mover_color, "food")
      events.append({
        "turn": turn,
        "type": "food",
        "color": mover_color,
        "agent": mover,
        "pos": nearestPoint(food_eaten),
      })

    capsule_eaten = state.data._capsuleEaten
    if capsule_eaten is not None:
      stats[mover_color]["capsules"] += 1
      active_capsules[mover_color].append({
        "turn": turn,
        "food": 0,
        "kills": 0,
        "deaths": 0,
      })
      events.append({
        "turn": turn,
        "type": "capsule",
        "color": mover_color,
        "agent": mover,
        "pos": nearestPoint(capsule_eaten),
      })

    score_change = state.data.scoreChange
    if score_change >= 3:
      stats["red"]["kill_score_events"] += 1
    elif score_change <= -3:
      stats["blue"]["kill_score_events"] += 1

    for index, before_agent in enumerate(before_states):
      after_agent = state.getAgentState(index)
      before_pos = before_agent.getPosition()
      after_pos = after_agent.getPosition()
      if before_pos is None or after_pos is None:
        continue
      color = color_for_index(index)
      before_grid = nearestPoint(before_pos)
      after_grid = nearestPoint(after_pos)
      died_as_pacman = (
        before_agent.isPacman and
        before_grid != starts[index] and
        after_grid == starts[index] and
        not after_agent.isPacman
      )
      if died_as_pacman:
        stats[color]["pacman_deaths"] += 1
        if before_agent.numCarrying > 0:
          stats[color]["carrying_deaths"] += 1
          stats[color]["carrying_lost"] += before_agent.numCarrying
        if before_grid in dead_ends:
          stats[color]["dead_end_deaths"] += 1
        if turn > len(actions) * 0.8:
          stats[color]["late_deaths"] += 1
        if was_enemy_return_conversion(before_states, state, index, before_grid):
          stats[color]["enemy_return_conversion_deaths"] += 1
        update_capsule_followups(active_capsules, color, "deaths")
        events.append({
          "turn": turn,
          "type": "pacman_death",
          "color": color,
          "agent": index,
          "pos": before_grid,
          "carrying": before_agent.numCarrying,
          "dead_end": before_grid in dead_ends,
        })

      scared_ghost_eaten = (
        not before_agent.isPacman and
        before_agent.scaredTimer > 0 and
        before_grid != starts[index] and
        after_grid == starts[index] and
        not after_agent.isPacman
      )
      if scared_ghost_eaten:
        eater = other_color(color)
        update_capsule_followups(active_capsules, eater, "kills")
        events.append({
          "turn": turn,
          "type": "scared_ghost_eaten",
          "eater": eater,
          "victim_color": color,
          "victim_agent": index,
          "pos": before_grid,
        })

    resolve_defense_events(state, pending_defense, stats, turn)
    expire_capsules(active_capsules, stats, turn, capsule_window)

  flush_capsules(active_capsules, stats)
  for color in ("red", "blue"):
    stats[color]["defense_unresolved"] = len(pending_defense[color])
    count = stats[color]["defense_response_count"]
    stats[color]["defense_response_avg"] = (
      stats[color]["defense_response_total"] / float(count)
      if count else None
    )

  final_score = state.data.score
  winner = winner_from_score(final_score)
  watched_result = None
  watched_stats = None
  watched_causes = []
  if watched_color is not None:
    watched_stats = stats[watched_color]
    if winner == "tie":
      watched_result = "tie"
    elif winner == watched_color:
      watched_result = "win"
    else:
      watched_result = "loss"
    watched_causes = loss_causes(
      watched_color, stats, final_score, watched_result)

  return {
    "path": path,
    "red_team": red_name,
    "blue_team": blue_name,
    "actions": len(actions),
    "final_score_red": final_score,
    "winner": winner,
    "stats": stats,
    "watched_team": team,
    "watched_color": watched_color,
    "watched_result": watched_result,
    "watched_stats": watched_stats,
    "loss_causes": watched_causes,
    "events": events,
  }


def loss_causes(color, stats, final_score, result):
  if result != "loss":
    return []
  own = stats[color]
  opp = stats[other_color(color)]
  causes = []
  if own["dead_end_deaths"] > 0:
    causes.append("dead_end_trap")
  if own["enemy_return_conversion_deaths"] > 0:
    causes.append("enemy_return_ghost_conversion")
  if own["carrying_deaths"] > 0 or own["pacman_deaths"] >= 2:
    causes.append("over_aggressive_death")
  if opp["food"] >= own["food"] + 4 or own["defense_unresolved"] >= 2:
    causes.append("failed_defense_tracking")
  if own["capsules"] > 0 and own["capsule_followup_deaths"] > 0:
    causes.append("capsule_bait")
  if own["food"] <= 2 and opp["food"] >= own["food"]:
    causes.append("low_food_pressure")
  if own["late_deaths"] > 0:
    causes.append("endgame_bad_return")
  if own["border_loop_ticks"] >= 5:
    causes.append("border_loop")
  if not causes:
    margin = abs(score_for_color(final_score, color))
    causes.append("small_margin_loss" if margin <= 3 else "unclassified_loss")
  return causes


def discover_paths(patterns):
  if patterns:
    paths = []
    for pattern in patterns:
      matched = glob.glob(pattern)
      paths.extend(matched if matched else [pattern])
    return sorted(dict.fromkeys(paths))
  return sorted(glob.glob(os.path.join("replay", "*.replay")))


def flatten_row(summary):
  watched = summary.get("watched_stats") or {}
  return {
    "path": summary["path"],
    "red_team": summary["red_team"],
    "blue_team": summary["blue_team"],
    "final_score_red": summary["final_score_red"],
    "winner": summary["winner"],
    "watched_team": summary["watched_team"],
    "watched_color": summary["watched_color"],
    "watched_result": summary["watched_result"],
    "loss_causes": ",".join(summary["loss_causes"]),
    "food": watched.get("food"),
    "capsules": watched.get("capsules"),
    "pacman_deaths": watched.get("pacman_deaths"),
    "carrying_deaths": watched.get("carrying_deaths"),
    "carrying_lost": watched.get("carrying_lost"),
    "dead_end_deaths": watched.get("dead_end_deaths"),
    "enemy_return_conversion_deaths": watched.get("enemy_return_conversion_deaths"),
    "border_loop_ticks": watched.get("border_loop_ticks"),
    "stops": watched.get("stops"),
    "defense_food_lost": watched.get("defense_food_lost"),
    "defense_response_avg": watched.get("defense_response_avg"),
    "defense_unresolved": watched.get("defense_unresolved"),
  }


def write_jsonl(path, summaries, include_events):
  if not path:
    return
  with open(path, "w") as handle:
    for summary in summaries:
      row = dict(summary)
      if not include_events:
        row.pop("events", None)
      handle.write(json.dumps(row, sort_keys=True) + "\n")


def write_csv(path, summaries):
  if not path or not summaries:
    return
  rows = [flatten_row(summary) for summary in summaries]
  fieldnames = list(rows[0].keys())
  with open(path, "w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)


def print_summary(summaries):
  print("file,winner,score,team,result,causes,food,caps,deaths,carry_deaths,dead_end,border_loop")
  for summary in summaries:
    watched = summary.get("watched_stats") or {}
    print("{},{},{},{},{},{},{},{},{},{},{},{}".format(
      os.path.basename(summary["path"]),
      summary["winner"],
      summary["final_score_red"],
      summary.get("watched_team"),
      summary.get("watched_result"),
      "|".join(summary.get("loss_causes") or []),
      watched.get("food"),
      watched.get("capsules"),
      watched.get("pacman_deaths"),
      watched.get("carrying_deaths"),
      watched.get("dead_end_deaths"),
      watched.get("border_loop_ticks"),
    ))


def parse_args(argv):
  parser = argparse.ArgumentParser(
    description="Analyze Capture replay files and classify common failure modes."
  )
  parser.add_argument("paths", nargs="*",
                      help="Replay files or glob patterns. Defaults to replay/*.replay.")
  parser.add_argument("--team", default="myTeam",
                      help="Team name to analyze from its own perspective.")
  parser.add_argument("--jsonl", default=DEFAULT_JSONL,
                      help="JSONL output path. Use empty string to disable.")
  parser.add_argument("--csv", default=DEFAULT_CSV,
                      help="CSV output path. Use empty string to disable.")
  parser.add_argument("--include-events", action="store_true",
                      help="Include full event lists in JSONL output.")
  parser.add_argument("--capsule-window", type=int, default=40,
                      help="Action window used for capsule follow-up accounting.")
  return parser.parse_args(argv)


def main(argv):
  args = parse_args(argv)
  paths = discover_paths(args.paths)
  if not paths:
    print("No replay files found.", file=sys.stderr)
    return 1

  summaries = [
    analyze_replay(path, team=args.team, capsule_window=args.capsule_window)
    for path in paths
  ]
  print_summary(summaries)
  write_jsonl(args.jsonl, summaries, args.include_events)
  write_csv(args.csv, summaries)
  if args.jsonl:
    print("\nWrote JSONL:", args.jsonl)
  if args.csv:
    print("Wrote CSV:", args.csv)
  return 0


if __name__ == "__main__":
  raise SystemExit(main(sys.argv[1:]))
