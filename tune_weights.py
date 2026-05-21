import argparse
import contextlib
import copy
import io
import json
import random
import time

import capture
import layout
import textDisplay


TEMPLATE_FILE = 'myTeam.py'
TEAM_FILE = '_tuneTeam.py'
RESULTS_FILE = 'tuning_results.jsonl'
BEST_FILE = 'tuning_best.json'


BASE_OFFENSE = {
  'score': 1650,
  'foodLeft': 135,
  'foodDist': 6,
  'capsuleDist': 11,
  'capsuleThreatBonus': 18,
  'homeDanger': 24,
  'deadEnd': 75,
  'depth': 0.4,
  'stop': 140,
  'reverse': 5,
}

BASE_DEFENSE = {
  'score': 1300,
  'onDefense': 650,
  'invaderCount': 2400,
  'invaderDist': 180,
  'patrolDist': 16,
  'capsuleGuard': 10,
  'stop': 160,
  'reverse': 12,
}

INT_BOUNDS = {
  'score': (900, 2600),
  'foodLeft': (70, 230),
  'foodDist': (2, 16),
  'capsuleDist': (2, 28),
  'capsuleThreatBonus': (0, 45),
  'homeDanger': (8, 55),
  'deadEnd': (20, 170),
  'stop': (60, 260),
  'reverse': (0, 25),
  'onDefense': (200, 1200),
  'invaderCount': (1000, 4200),
  'invaderDist': (70, 330),
  'patrolDist': (4, 42),
  'capsuleGuard': (0, 35),
}


def dict_source(name, values):
  lines = [f"  {name} = {{"]
  for key, value in values.items():
    if isinstance(value, float):
      lines.append(f"    '{key}': {value:.4g},")
    else:
      lines.append(f"    '{key}': {int(value)},")
  lines.append('  }')
  return '\n'.join(lines)


def replace_class_dict(text, name, values):
  marker = f"  {name} = {{"
  start = text.index(marker)
  end = text.index('\n  }', start) + len('\n  }')
  return text[:start] + dict_source(name, values) + text[end:]


def write_team(offense, defense):
  with open(TEMPLATE_FILE, 'r') as handle:
    text = handle.read()
  text = replace_class_dict(text, 'OFFENSE_ADAPTIVE', offense)
  text = replace_class_dict(text, 'DEFENSE_PROFILE', defense)
  with open(TEAM_FILE, 'w') as handle:
    handle.write(text)


def clamp_value(key, value):
  if key == 'depth':
    return round(max(-0.5, min(2.0, value)), 3)
  low, high = INT_BOUNDS[key]
  return int(max(low, min(high, round(value))))


def mutate_profile(base, scale):
  profile = {}
  for key, value in base.items():
    if key == 'depth':
      profile[key] = clamp_value(key, value + random.uniform(-0.45, 0.45) * scale)
    else:
      factor = 1.0 + random.uniform(-scale, scale)
      profile[key] = clamp_value(key, value * factor)
  return profile


def random_candidate(best=None):
  if best is None or random.random() < 0.35:
    offense_base = BASE_OFFENSE
    defense_base = BASE_DEFENSE
    scale = random.uniform(0.12, 0.55)
  else:
    offense_base = best['offense']
    defense_base = best['defense']
    scale = random.uniform(0.05, 0.28)
  return {
    'offense': mutate_profile(offense_base, scale),
    'defense': mutate_profile(defense_base, scale),
  }


def run_one(red_team, blue_team, red_args=None, blue_args=None, layout_name='defaultCapture'):
  red_args = red_args or {}
  blue_args = blue_args or {}
  with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    red_agents = capture.loadAgents(True, red_team, True, red_args)
    blue_agents = capture.loadAgents(False, blue_team, True, blue_args)
    agents = sum([list(pair) for pair in zip(red_agents, blue_agents)], [])
    lay = layout.getLayout(layout_name)
    display = textDisplay.NullGraphics()
    rules = capture.CaptureRules(quiet=True)
    game = rules.newGame(lay, agents, display, 3000, True, True)
    time_list = game.run(True)
  return game.state.data.score, time_list


def evaluate(candidate, quick_games, layouts):
  write_team(candidate['offense'], candidate['defense'])
  matches = []
  for layout_name in layouts:
    matches.extend([('_tuneTeam', 'baselineTeam', layout_name, 1),
                    ('baselineTeam', '_tuneTeam', layout_name, -1)])

  # Internal opponents catch strategies that only exploit baselineTeam.
  for _ in range(quick_games):
    matches.extend([('_tuneTeam', 'myTeam_v1', 'defaultCapture', 1),
                    ('myTeam_v1', '_tuneTeam', 'defaultCapture', -1)])

  wins = 0
  ties = 0
  margin = 0
  max_time = 0.0
  details = []
  for red_team, blue_team, layout_name, side in matches:
    score, time_list = run_one(red_team, blue_team, layout_name=layout_name)
    candidate_margin = score if side == 1 else -score
    margin += candidate_margin
    if candidate_margin > 0:
      wins += 1
    elif candidate_margin == 0:
      ties += 1
    if time_list:
      if side == 1:
        relevant = time_list[0] + time_list[2]
      else:
        relevant = time_list[1] + time_list[3]
      if relevant:
        max_time = max(max_time, max(relevant))
    details.append(candidate_margin)

  games = len(matches)
  losses = games - wins - ties
  fitness = wins * 1000 + ties * 160 + margin * 3 - losses * 250
  if max_time > 0.2:
    fitness -= int(max_time * 1000)
  return {
    'fitness': fitness,
    'wins': wins,
    'ties': ties,
    'losses': losses,
    'games': games,
    'margin': margin,
    'max_time': max_time,
    'details': details,
  }


def save_result(candidate, result, iteration):
  row = {
    'iteration': iteration,
    'result': result,
    'offense': candidate['offense'],
    'defense': candidate['defense'],
  }
  with open(RESULTS_FILE, 'a') as handle:
    handle.write(json.dumps(row, sort_keys=True) + '\n')


def save_best(best_candidate, best_result):
  with open(BEST_FILE, 'w') as handle:
    json.dump({
      'result': best_result,
      'offense': best_candidate['offense'],
      'defense': best_candidate['defense'],
    }, handle, indent=2, sort_keys=True)


def main():
  parser = argparse.ArgumentParser()
  parser.add_argument('--minutes', type=float, default=10.0)
  parser.add_argument('--seed', type=int, default=17182)
  parser.add_argument('--quick-games', type=int, default=1)
  parser.add_argument('--layouts', default='defaultCapture')
  args = parser.parse_args()

  random.seed(args.seed)
  layouts = [item.strip() for item in args.layouts.split(',') if item.strip()]
  deadline = time.time() + args.minutes * 60

  best_candidate = {
    'offense': copy.deepcopy(BASE_OFFENSE),
    'defense': copy.deepcopy(BASE_DEFENSE),
  }
  best_result = evaluate(best_candidate, args.quick_games, layouts)
  save_result(best_candidate, best_result, 0)
  save_best(best_candidate, best_result)
  print('initial', best_result, flush=True)

  iteration = 1
  while time.time() < deadline:
    candidate = random_candidate(best_candidate)
    result = evaluate(candidate, args.quick_games, layouts)
    save_result(candidate, result, iteration)
    if result['fitness'] > best_result['fitness']:
      best_candidate = candidate
      best_result = result
      save_best(best_candidate, best_result)
      print('best', iteration, best_result, best_candidate, flush=True)
    elif iteration % 10 == 0:
      print('iter', iteration, 'current', result['fitness'], 'best', best_result['fitness'], flush=True)
    iteration += 1

  write_team(best_candidate['offense'], best_candidate['defense'])
  print('final_best', best_result, best_candidate, flush=True)


if __name__ == '__main__':
  main()
