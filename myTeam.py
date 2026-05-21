# myTeam.py
# ---------
# CSE 17182 Project 3 경쟁용 Pacman Capture 에이전트.
#
# 최종 제출 기본 조합은 AdaptiveAgent 두 명이다.
# 아래 Balanced/Pressure 계열 클래스는 로컬 실험용 후보 팀 파일에서 비교할 때 사용한다.

from captureAgents import CaptureAgent
from game import Directions, Actions
from util import nearestPoint, manhattanDistance
import random


# 같은 팀의 두 에이전트가 공유하는 매우 작은 메모리.
# 방어 중 사라진 food 위치를 공유해 보이지 않는 침입자를 추적하는 데 쓴다.
TEAM_MEMORY = {}

STYLE_UNKNOWN = 'UNKNOWN'
STYLE_DOUBLE_ATTACK = 'DOUBLE_ATTACK'
STYLE_HARD_DEFENSE = 'HARD_DEFENSE'
STYLE_CAPSULE_RUSH = 'CAPSULE_RUSH'
STYLE_FOOD_RUSH = 'FOOD_RUSH'
STYLE_AMBUSH = 'AMBUSH'
STYLE_PASSIVE = 'PASSIVE'


def createTeam(firstIndex, secondIndex, isRed,
               first='AdaptiveAgent', second='AdaptiveAgent'):
  # 평가 시스템은 이 함수로 팀을 생성하므로 시그니처를 유지해야 한다.
  return [eval(first)(firstIndex), eval(second)(secondIndex)]


class SmartCaptureAgent(CaptureAgent):
  """모든 전략 변형이 공유하는 빠른 feature 기반 평가 에이전트."""

  # 안정형 공격 프로필: 공격과 생존을 균형 있게 본다.
  OFFENSE_BALANCED = {
    'score': 1500,
    'foodLeft': 120,
    'foodDist': 5,
    'capsuleDist': 10,
    'capsuleThreatBonus': 18,
    'homeDanger': 22,
    'deadEnd': 70,
    'depth': 0,
    'stop': 140,
    'reverse': 7,
  }

  # 압박형 공격 프로필: 두 에이전트가 서로 다른 lane으로 깊게 들어갈 때 사용한다.
  OFFENSE_PRESSURE = {
    'score': 1750,
    'foodLeft': 145,
    'foodDist': 7,
    'capsuleDist': 7,
    'capsuleThreatBonus': 12,
    'homeDanger': 12,
    'deadEnd': 45,
    'depth': 1.2,
    'stop': 120,
    'reverse': 4,
  }

  # 최종 기본 공격 프로필: baseline과 내부 후보전에서 가장 안정적인 값.
  OFFENSE_ADAPTIVE = {
    'score': 1650,
    'foodLeft': 165,
    'foodDist': 7,
    'capsuleDist': 11,
    'capsuleThreatBonus': 18,
    'homeDanger': 24,
    'deadEnd': 75,
    'depth': 0.8,
    'stop': 140,
    'reverse': 5,
  }

  # 7단계 style별 공격 보정. 기본 profile을 직접 바꾸지 않고,
  # AdaptiveAgent가 공격 평가를 할 때만 복사본에 곱해 적용한다.
  STYLE_OFFENSE_MULTIPLIERS = {
    STYLE_DOUBLE_ATTACK: {
      'foodLeft': 1.04,
      'homeDanger': 1.12,
      'deadEnd': 1.12,
      'depth': 0.75,
    },
    STYLE_FOOD_RUSH: {
      'foodLeft': 1.10,
      'foodDist': 1.08,
      'homeDanger': 1.05,
      'depth': 1.05,
    },
    STYLE_CAPSULE_RUSH: {
      'foodLeft': 1.04,
      'capsuleDist': 1.25,
      'capsuleThreatBonus': 1.20,
      'homeDanger': 1.05,
    },
    STYLE_HARD_DEFENSE: {
      'foodLeft': 1.06,
      'foodDist': 1.03,
      'capsuleDist': 1.18,
      'homeDanger': 1.00,
      'depth': 1.03,
    },
    STYLE_AMBUSH: {
      'capsuleDist': 1.08,
      'homeDanger': 1.20,
      'deadEnd': 1.35,
      'depth': 0.82,
      'stop': 1.12,
      'reverse': 1.18,
    },
    STYLE_PASSIVE: {
      'foodLeft': 1.08,
      'foodDist': 1.04,
      'homeDanger': 0.98,
      'depth': 1.05,
      'stop': 0.94,
      'reverse': 0.96,
    },
  }

  # 수비 프로필: 침입자 추격, 순찰, capsule 방어를 평가한다.
  DEFENSE_PROFILE = {
    'score': 1300,
    'onDefense': 650,
    'invaderCount': 2400,
    'invaderDist': 180,
    'patrolDist': 16,
    'capsuleGuard': 10,
    'stop': 160,
    'reverse': 12,
  }

  def __init__(self, index, lane=None):
    CaptureAgent.__init__(self, index)
    self.lane = lane
    self.start = None
    self.width = 0
    self.height = 0
    self.midX = 0
    self.homeBorder = []
    self.patrolPoints = []
    self.legalPositions = []
    self.deadEndDepth = {}
    self.memory = None
    self.teamOrder = 0
    self.recentPositions = []

  def registerInitialState(self, gameState):
    self.start = gameState.getAgentPosition(self.index)
    CaptureAgent.registerInitialState(self, gameState)

    # 매 게임 시작 시 정적 맵 정보를 계산해 매 턴의 계산량을 줄인다.
    self.walls = gameState.getWalls()
    self.width = self.walls.width
    self.height = self.walls.height
    self.midX = self.width // 2
    self.legalPositions = [
      (x, y)
      for x in range(self.width)
      for y in range(self.height)
      if not self.walls[x][y]
    ]
    self.homeBorder = self._computeHomeBorder()
    self.patrolPoints = self._computePatrolPoints(gameState)
    self.deadEndDepth = self._computeDeadEnds()
    self.recentPositions = []

    team = tuple(self.getTeam(gameState))
    self.teamOrder = list(team).index(self.index)
    # capture.py가 여러 게임을 한 프로세스에서 실행하므로, 첫 번째 팀원이
    # 새 게임마다 공유 메모리를 초기화한다. 이전 게임 정보가 섞이면 판단이 흔들린다.
    if team not in TEAM_MEMORY or self.teamOrder == 0:
      TEAM_MEMORY[team] = {
        'lastEaten': None,
        'lastEatenTime': None,
        'opponentProfile': self._newOpponentProfile(gameState),
        'lastProfileTimeleft': None,
      }
    self.memory = TEAM_MEMORY[team]

  def chooseAction(self, gameState):
    self._updateMemory(gameState)
    self._rememberPosition(gameState)
    actions = gameState.getLegalActions(self.index)
    if not actions:
      return Directions.STOP

    # 모든 legal action의 점수를 계산하고 최고점 중 하나를 고른다.
    # 동점은 랜덤으로 풀어 반복적인 움직임을 줄인다.
    values = [(self.evaluateAction(gameState, action), action) for action in actions]
    bestValue = max(value for value, action in values)
    bestActions = [action for value, action in values if value == bestValue]
    return random.choice(bestActions)

  def evaluateAction(self, gameState, action):
    return self.evaluateOffense(gameState, action, self.OFFENSE_ADAPTIVE)

  def getSuccessor(self, gameState, action):
    # Pacman 프로젝트에서는 반 칸 위치가 생길 수 있다. 실제 격자 위치까지
    # 한 번 더 전진시켜 feature 계산이 grid point 기준으로 안정되게 한다.
    successor = gameState.generateSuccessor(self.index, action)
    pos = successor.getAgentState(self.index).getPosition()
    if pos != nearestPoint(pos):
      return successor.generateSuccessor(self.index, action)
    return successor

  def _computeHomeBorder(self):
    # 우리 진영으로 복귀 가능한 중앙 경계 칸들을 미리 계산한다.
    # 공격수가 먹은 food를 들고 돌아올 때 home distance 계산에 사용한다.
    primaryX = self.midX - 1 if self.red else self.midX
    candidates = [(primaryX, y) for y in range(1, self.height - 1)
                  if not self.walls[primaryX][y]]
    if candidates:
      return candidates

    cols = range(max(1, self.midX - 3), min(self.width - 1, self.midX + 3))
    for x in cols:
      if self._isHome((x, 1)):
        candidates.extend((x, y) for y in range(1, self.height - 1)
                          if not self.walls[x][y])
    return candidates or [self.start]

  def _computePatrolPoints(self, gameState):
    # 수비수가 invader를 보지 못할 때 지킬 순찰 지점.
    # 방어 food와 capsule에 가까운 중앙 경계 지점을 우선한다.
    border = self.homeBorder[:]
    defending = self.getFoodYouAreDefending(gameState).asList()
    capsules = self.getCapsulesYouAreDefending(gameState)
    targets = defending + capsules
    if targets:
      scored = []
      for p in border:
        near = min(manhattanDistance(p, t) for t in targets)
        centerBias = abs(p[1] - self.height / 2.0)
        scored.append((near + 0.2 * centerBias, p))
      border = [p for _, p in sorted(scored)]

    if len(border) <= 4:
      return border
    return [border[0], border[len(border) // 3],
            border[(2 * len(border)) // 3], border[-1]]

  def _computeDeadEnds(self):
    # 막다른 길 깊이를 계산한다. 적 ghost가 가까울 때 깊은 dead-end로
    # 들어가면 탈출이 어려우므로 공격 평가에서 벌점을 준다.
    graph = {}
    for pos in self.legalPositions:
      neighbors = [n for n in Actions.getLegalNeighbors(pos, self.walls)
                   if n != pos]
      graph[pos] = neighbors

    depths = {}
    leaves = [p for p, ns in graph.items() if len(ns) <= 1]
    for leaf in leaves:
      prev = None
      cur = leaf
      depth = 1
      while cur in graph and cur not in depths and len(graph[cur]) <= 2:
        depths[cur] = depth
        nexts = [n for n in graph[cur] if n != prev]
        if len(nexts) != 1:
          break
        prev, cur = cur, nexts[0]
        depth += 1
    return depths

  def _emptyOpponentStats(self):
    # 상대별 관찰 카운터. 관측되지 않은 턴은 억지로 추정하지 않고,
    # 보이는 행동과 food/capsule 변화만 누적해 분류가 흔들리지 않게 한다.
    return {
      'visibleTurns': 0,
      'pacmanTurns': 0,
      'ghostTurns': 0,
      'capsuleNearTurns': 0,
      'borderTurns': 0,
      'deepPacmanTurns': 0,
      'ambushTurns': 0,
      'foodEvents': 0,
      'capsuleEvents': 0,
      'deathEvents': 0,
      'killEvents': 0,
      'lastSeen': None,
      'lastSeenTime': None,
    }

  def _newOpponentProfile(self, gameState):
    # 4단계 OpponentProfile: 두 에이전트가 공유하는 상대 성향 메모리다.
    # style은 UNKNOWN으로 시작해 충분한 관찰이 쌓이면 보수적으로 바뀐다.
    return {
      'turns': 0,
      'style': STYLE_UNKNOWN,
      'styleScores': {},
      'defendingFoodLost': 0,
      'recentDefendingFoodLoss': [],
      'defendingCapsulesLost': 0,
      'recentCapsuleLoss': [],
      'opponentDeaths': 0,
      'ourDeaths': 0,
      'possiblePositions': {
        enemy: set(self.legalPositions)
        for enemy in self.getOpponents(gameState)
      },
      'recentInferenceEvents': [],
      'lastInferenceTimeleft': None,
      'opponents': {
        enemy: self._emptyOpponentStats()
        for enemy in self.getOpponents(gameState)
      },
    }

  def _opponentProfile(self, gameState):
    profile = self.memory.get('opponentProfile')
    if profile is None:
      profile = self._newOpponentProfile(gameState)
      self.memory['opponentProfile'] = profile

    opponents = profile.setdefault('opponents', {})
    for enemy in self.getOpponents(gameState):
      if enemy not in opponents:
        opponents[enemy] = self._emptyOpponentStats()

    possible = profile.setdefault('possiblePositions', {})
    for enemy in self.getOpponents(gameState):
      if enemy not in possible:
        possible[enemy] = set(self.legalPositions)
    profile.setdefault('recentInferenceEvents', [])
    return profile

  def _opponentStyle(self):
    if self.memory is None:
      return STYLE_UNKNOWN
    profile = self.memory.get('opponentProfile')
    if profile is None:
      return STYLE_UNKNOWN
    return profile.get('style', STYLE_UNKNOWN)

  def _nearCenterBorder(self, pos, limit=2):
    if pos is None:
      return False
    return min(abs(pos[0] - self.midX), abs(pos[0] - (self.midX - 1))) <= limit

  def _closestVisibleOpponentIndex(self, gameState, target, pacmanOnly=False):
    candidates = []
    for enemyIndex in self.getOpponents(gameState):
      enemy = gameState.getAgentState(enemyIndex)
      pos = enemy.getPosition()
      if pos is None:
        continue
      if pacmanOnly and not enemy.isPacman:
        continue
      candidates.append((self.getMazeDistance(nearestPoint(pos), target),
                         enemyIndex))
    if not candidates:
      return None
    return min(candidates)[1]

  def _expandedPossiblePositions(self, positions):
    expanded = set()
    for pos in positions:
      if pos not in self.legalPositions:
        continue
      expanded.add(pos)
      for neighbor in Actions.getLegalNeighbors(pos, self.walls):
        if neighbor in self.legalPositions:
          expanded.add(neighbor)
    return expanded or set(self.legalPositions)

  def _noisyFilteredPositions(self, gameState, positions, enemyIndex):
    distances = gameState.getAgentDistances()
    if distances is None or enemyIndex >= len(distances):
      return positions

    myPos = gameState.getAgentPosition(self.index)
    if myPos is None:
      return positions

    noisy = distances[enemyIndex]
    filtered = [
      pos for pos in positions
      if gameState.getDistanceProb(manhattanDistance(myPos, pos), noisy) > 0
    ]
    return set(filtered)

  def _eventNeighborhood(self, target, radius):
    return {
      pos for pos in self.legalPositions
      if self._isHome(pos) and manhattanDistance(pos, target) <= radius
    }

  def _assignInferenceEvent(self, gameState, target, radius=4):
    profile = self._opponentProfile(gameState)
    possible = profile['possiblePositions']
    candidates = []
    for enemyIndex in self.getOpponents(gameState):
      enemy = gameState.getAgentState(enemyIndex)
      pos = enemy.getPosition()
      if pos is not None:
        if enemy.isPacman:
          candidates.append((self.getMazeDistance(nearestPoint(pos), target),
                             enemyIndex))
        continue

      enemyPositions = possible.get(enemyIndex, set())
      if enemyPositions:
        near = min(manhattanDistance(target, p) for p in enemyPositions)
      else:
        near = 999
      candidates.append((near, enemyIndex))

    if not candidates:
      return

    enemyIndex = min(candidates)[1]
    neighborhood = self._eventNeighborhood(target, radius)
    if neighborhood:
      possible[enemyIndex] = neighborhood
    profile['recentInferenceEvents'].append({
      'timeleft': gameState.data.timeleft,
      'pos': target,
      'enemy': enemyIndex,
    })

  def _updateNoisyInvaderTracking(self, gameState, prev):
    profile = self._opponentProfile(gameState)
    if profile.get('lastInferenceTimeleft') == gameState.data.timeleft:
      return
    profile['lastInferenceTimeleft'] = gameState.data.timeleft

    possible = profile['possiblePositions']
    for enemyIndex in self.getOpponents(gameState):
      enemy = gameState.getAgentState(enemyIndex)
      pos = enemy.getPosition()
      if pos is not None:
        possible[enemyIndex] = {nearestPoint(pos)}
        continue

      prior = possible.get(enemyIndex, set(self.legalPositions))
      expanded = self._expandedPossiblePositions(prior)
      filtered = self._noisyFilteredPositions(gameState, expanded, enemyIndex)
      if filtered:
        possible[enemyIndex] = filtered
      else:
        fallback = self._noisyFilteredPositions(
          gameState, set(self.legalPositions), enemyIndex)
        possible[enemyIndex] = fallback or expanded

    if prev is not None:
      oldFood = set(self.getFoodYouAreDefending(prev).asList())
      newFood = set(self.getFoodYouAreDefending(gameState).asList())
      for foodPos in oldFood - newFood:
        self._assignInferenceEvent(gameState, foodPos, radius=5)

      oldCapsules = set(self.getCapsulesYouAreDefending(prev))
      newCapsules = set(self.getCapsulesYouAreDefending(gameState))
      for capsulePos in oldCapsules - newCapsules:
        self._assignInferenceEvent(gameState, capsulePos, radius=6)

    now = gameState.data.timeleft
    profile['recentInferenceEvents'] = [
      event for event in profile['recentInferenceEvents']
      if event['timeleft'] - now <= 220
    ]

  def _updateOpponentProfile(self, gameState, prev):
    if self.memory.get('lastProfileTimeleft') == gameState.data.timeleft:
      return
    self.memory['lastProfileTimeleft'] = gameState.data.timeleft

    profile = self._opponentProfile(gameState)
    profile['turns'] += 1
    now = gameState.data.timeleft
    capsules = self.getCapsulesYouAreDefending(gameState)

    for enemyIndex in self.getOpponents(gameState):
      enemy = gameState.getAgentState(enemyIndex)
      pos = enemy.getPosition()
      if pos is None:
        continue

      pos = nearestPoint(pos)
      stats = profile['opponents'][enemyIndex]
      stats['visibleTurns'] += 1
      stats['lastSeen'] = pos
      stats['lastSeenTime'] = now

      if enemy.isPacman:
        stats['pacmanTurns'] += 1
        if self._homeDepth(pos) >= 3:
          stats['deepPacmanTurns'] += 1
      else:
        stats['ghostTurns'] += 1
        if self._nearCenterBorder(pos, limit=2):
          stats['borderTurns'] += 1
        if enemy.scaredTimer <= 1:
          nearTrap = self.deadEndDepth.get(pos, 0) >= 2
          if nearTrap or self._nearCenterBorder(pos, limit=2):
            stats['ambushTurns'] += 1

      if capsules:
        capsuleDist = self._exactDistanceToClosest(pos, capsules)
        if capsuleDist is not None and capsuleDist <= 5:
          stats['capsuleNearTurns'] += 1

    if prev is not None:
      oldFood = set(self.getFoodYouAreDefending(prev).asList())
      newFood = set(self.getFoodYouAreDefending(gameState).asList())
      eatenFood = list(oldFood - newFood)
      if eatenFood:
        profile['defendingFoodLost'] += len(eatenFood)
        profile['recentDefendingFoodLoss'].append((now, len(eatenFood)))
        for foodPos in eatenFood:
          enemyIndex = self._closestVisibleOpponentIndex(
            gameState, foodPos, pacmanOnly=True)
          if enemyIndex is not None:
            profile['opponents'][enemyIndex]['foodEvents'] += 1

      oldCapsules = set(self.getCapsulesYouAreDefending(prev))
      newCapsules = set(self.getCapsulesYouAreDefending(gameState))
      eatenCapsules = list(oldCapsules - newCapsules)
      if eatenCapsules:
        profile['defendingCapsulesLost'] += len(eatenCapsules)
        profile['recentCapsuleLoss'].append((now, len(eatenCapsules)))
        for capsulePos in eatenCapsules:
          enemyIndex = self._closestVisibleOpponentIndex(
            gameState, capsulePos, pacmanOnly=True)
          if enemyIndex is not None:
            profile['opponents'][enemyIndex]['capsuleEvents'] += 1

      for enemyIndex in self.getOpponents(gameState):
        oldEnemy = prev.getAgentState(enemyIndex)
        newEnemy = gameState.getAgentState(enemyIndex)
        oldPos = oldEnemy.getPosition()
        newPos = newEnemy.getPosition()
        if oldPos is None or newPos is None:
          continue
        start = gameState.getInitialAgentPosition(enemyIndex)
        if (oldEnemy.isPacman and nearestPoint(oldPos) != start and
            nearestPoint(newPos) == start and not newEnemy.isPacman):
          profile['opponents'][enemyIndex]['deathEvents'] += 1
          profile['opponentDeaths'] += 1

      for teammate in self.getTeam(gameState):
        oldAlly = prev.getAgentState(teammate)
        newAlly = gameState.getAgentState(teammate)
        oldPos = oldAlly.getPosition()
        newPos = newAlly.getPosition()
        if oldPos is None or newPos is None:
          continue
        start = gameState.getInitialAgentPosition(teammate)
        if (oldAlly.isPacman and nearestPoint(oldPos) != start and
            nearestPoint(newPos) == start and not newAlly.isPacman):
          profile['ourDeaths'] += 1
          enemyIndex = self._closestVisibleOpponentIndex(
            gameState, nearestPoint(oldPos), pacmanOnly=False)
          if enemyIndex is not None:
            profile['opponents'][enemyIndex]['killEvents'] += 1

    profile['recentDefendingFoodLoss'] = [
      (timeleft, count)
      for timeleft, count in profile['recentDefendingFoodLoss']
      if timeleft - now <= 180
    ]
    profile['recentCapsuleLoss'] = [
      (timeleft, count)
      for timeleft, count in profile['recentCapsuleLoss']
      if timeleft - now <= 220
    ]
    profile['style'], profile['styleScores'] = self._classifyOpponentProfile(
      profile)

  def _classifyOpponentProfile(self, profile):
    # 5단계 상대 유형 분류. UNKNOWN을 넓게 유지해 오분류가 baseline 성능을
    # 망치지 않게 하고, 확실한 신호가 쌓인 뒤에만 정책 전환을 허용한다.
    turns = max(1, profile.get('turns', 0))
    if turns < 30:
      return STYLE_UNKNOWN, {}

    opponents = profile.get('opponents', {})
    visibleTurns = max(1, sum(s['visibleTurns'] for s in opponents.values()))
    pacmanTurns = sum(s['pacmanTurns'] for s in opponents.values())
    ghostTurns = sum(s['ghostTurns'] for s in opponents.values())
    deepTurns = sum(s['deepPacmanTurns'] for s in opponents.values())
    capsuleNear = sum(s['capsuleNearTurns'] for s in opponents.values())
    borderTurns = sum(s['borderTurns'] for s in opponents.values())
    ambushTurns = sum(s['ambushTurns'] for s in opponents.values())
    opponentKillEvents = sum(s['killEvents'] for s in opponents.values())

    pacmanRatio = pacmanTurns / float(visibleTurns)
    ghostRatio = ghostTurns / float(visibleTurns)
    deepRatio = deepTurns / float(max(1, pacmanTurns))
    borderRatio = borderTurns / float(visibleTurns)
    ambushRatio = ambushTurns / float(visibleTurns)
    recentFoodLoss = sum(count for _, count in
                         profile.get('recentDefendingFoodLoss', []))
    recentCapsuleLoss = sum(count for _, count in
                            profile.get('recentCapsuleLoss', []))
    attackers = sum(
      1 for s in opponents.values()
      if s['pacmanTurns'] >= max(5, turns * 0.18)
    )

    scores = {
      STYLE_DOUBLE_ATTACK: (
        attackers * 1.6 + pacmanRatio * 4.2 + recentFoodLoss * 0.7),
      STYLE_FOOD_RUSH: (
        recentFoodLoss * 1.9 + profile['defendingFoodLost'] * 0.25 +
        deepRatio * 2.8 + pacmanRatio * 1.0),
      STYLE_CAPSULE_RUSH: (
        recentCapsuleLoss * 5.0 + profile['defendingCapsulesLost'] * 2.4 +
        capsuleNear * 0.12),
      STYLE_HARD_DEFENSE: (
        ghostRatio * 2.1 + borderRatio * 2.0 - pacmanRatio * 1.2),
      STYLE_AMBUSH: (
        ambushRatio * 4.8 + opponentKillEvents * 1.4 +
        profile['ourDeaths'] * 0.8),
      STYLE_PASSIVE: (
        (1.0 - min(1.0, pacmanRatio)) * 1.2 +
        (1.0 if profile['defendingFoodLost'] == 0 else 0.0) +
        (1.0 if turns > 80 else 0.0)),
    }

    bestStyle, bestScore = max(scores.items(), key=lambda item: item[1])
    if bestScore < 2.2:
      return STYLE_UNKNOWN, scores
    return bestStyle, scores

  def _updateMemory(self, gameState):
    # 이전 관측과 현재 관측의 방어 food 차이를 비교해 먹힌 food 위치를 기록한다.
    # 보이지 않는 invader가 있을 때 수비수가 이 위치로 이동할 수 있다.
    prev = self.getPreviousObservation()
    if prev is not None:
      oldFood = set(self.getFoodYouAreDefending(prev).asList())
      newFood = set(self.getFoodYouAreDefending(gameState).asList())
      eaten = list(oldFood - newFood)
      if eaten:
        myPos = gameState.getAgentState(self.index).getPosition()
        self.memory['lastEaten'] = min(
          eaten, key=lambda p: manhattanDistance(myPos, p))
        self.memory['lastEatenTime'] = gameState.data.timeleft

    if self.memory.get('lastEatenTime') is not None:
      age = self.memory['lastEatenTime'] - gameState.data.timeleft
      if age > 90:
        self.memory['lastEaten'] = None
        self.memory['lastEatenTime'] = None

    self._updateOpponentProfile(gameState, prev)
    self._updateNoisyInvaderTracking(gameState, prev)

  def _isHome(self, pos):
    if self.red:
      return pos[0] < self.width / 2
    return pos[0] >= self.width / 2

  def _enemyDepth(self, pos):
    if self.red:
      return max(0, pos[0] - self.midX + 1)
    return max(0, self.midX - pos[0])

  def _homeDepth(self, pos):
    if self.red:
      return max(0, self.midX - pos[0])
    return max(0, pos[0] - self.midX + 1)

  def _visibleEnemies(self, gameState):
    # 관측 범위 밖의 적은 position이 None이다. 거리 계산 전에 항상 걸러낸다.
    enemies = [gameState.getAgentState(i) for i in self.getOpponents(gameState)]
    return [enemy for enemy in enemies if enemy.getPosition() is not None]

  def _visibleInvaders(self, gameState):
    return [enemy for enemy in self._visibleEnemies(gameState) if enemy.isPacman]

  def _visibleGhosts(self, gameState):
    return [enemy for enemy in self._visibleEnemies(gameState)
            if not enemy.isPacman]

  def _distanceToClosest(self, pos, targets, limit=8):
    # 모든 target에 대해 maze distance를 계산하면 느릴 수 있으므로
    # Manhattan 기준 가까운 후보 몇 개만 골라 정확한 maze distance를 계산한다.
    if not targets:
      return None
    closeTargets = sorted(targets, key=lambda t: manhattanDistance(pos, t))[:limit]
    return min(self.getMazeDistance(pos, target) for target in closeTargets)

  def _exactDistanceToClosest(self, pos, targets):
    # Capsule은 food보다 수가 훨씬 적다. 후보를 자르지 않고 모든 capsule에 대해
    # 실제 maze distance를 계산해야 위험 감수 공격 경로가 정확해진다.
    if not targets:
      return None
    return min(self.getMazeDistance(pos, target) for target in targets)

  def _distanceToHome(self, pos):
    return self._distanceToClosest(pos, self.homeBorder, limit=6) or 0

  def _riskOn(self, gameState):
    # baseline 상대로는 리드를 지키고, 강한 상대와의 동점/열세/후반에는
    # 두 번째 agent까지 공격에 투입한다. food가 거의 없으면 무리할 이유가 없다.
    score = self.getScore(gameState)
    foodLeft = len(self.getFood(gameState).asList())
    if foodLeft <= 2:
      return False
    if score <= -4:
      return True
    if score < 0 and gameState.data.timeleft < 900:
      return True
    if score == 0 and gameState.data.timeleft < 520:
      return True
    if score <= 2 and gameState.data.timeleft < 160:
      return True

    return False

  def _foodClusterCount(self, pos, food):
    # risk-on일 때 단일 food가 아니라 4개 이상 먹고 빠질 가능성이 있는지 본다.
    # food 전체에 maze distance를 계산하지 않고 가까운 후보만 확인한다.
    if not food:
      return 0
    closeFood = sorted(food, key=lambda t: manhattanDistance(pos, t))[:10]
    return sum(1 for target in closeFood
               if self.getMazeDistance(pos, target) <= 8)

  def _scaredGhostChaseValue(self, gameState, successor, pos, food, riskOn):
    # capsule을 먹어 상대 ghost가 scared 상태라면 food 공격을 유지하면서
    # 가까운 ghost kill(+3점) 기회를 적극적으로 본다.
    myState = successor.getAgentState(self.index)
    if not myState.isPacman:
      return 0

    scoreDelta = self.getScore(successor) - self.getScore(gameState)
    if scoreDelta <= -3:
      # 이 프로젝트의 충돌 처리에서는 직접 접촉이 점수상 손해가 되는 경우가 있다.
      # 실제 점수가 나빠지는 행동은 chase 보상으로 덮지 않는다.
      return -5000
    score = self.getScore(gameState)

    scaredGhosts = [
      ghost for ghost in self._visibleGhosts(successor)
      if ghost.scaredTimer > 2 and ghost.getPosition() is not None
    ]
    if not scaredGhosts:
      return 0

    reachable = []
    for ghost in scaredGhosts:
      dist = self.getMazeDistance(pos, ghost.getPosition())
      if ghost.scaredTimer > dist + 1:
        reachable.append((dist, ghost.scaredTimer))
    if not reachable:
      return 0

    ghostDist, scaredTime = min(reachable)
    chaseLimit = 7 if riskOn else 3
    foodDist = self._distanceToClosest(pos, food, limit=6)
    if not riskOn:
      if score > 0:
        return 0
      if ghostDist > 2 or scaredTime <= ghostDist + 3:
        return 0
      if foodDist is None or foodDist > 2:
        return 0
    if ghostDist > chaseLimit:
      return 0

    value = (chaseLimit - ghostDist + 1) * (210 if riskOn else 120)
    value += min(scaredTime, 12) * (20 if riskOn else 12)
    if ghostDist <= 2:
      value += 450 if riskOn else 260
    if scoreDelta >= 3:
      value += 4200

    # scared ghost 추격이 food 공격을 대체하지 않고, 근처 food를 먹는 경로와
    # 같이 선택되도록 가까운 food가 있으면 보상을 조금 더한다.
    if foodDist is not None and foodDist <= 3:
      value += 120
    return value

  def _currentDirection(self, gameState):
    conf = gameState.getAgentState(self.index).configuration
    if conf is None:
      return Directions.STOP
    return conf.direction

  def _actionPenalty(self, gameState, action, stopWeight, reverseWeight):
    # STOP과 즉시 후진은 경기 시간을 낭비하고 진동 행동을 만들기 쉬워 벌점을 준다.
    penalty = 0
    if action == Directions.STOP:
      penalty -= stopWeight
    reverse = Directions.REVERSE[self._currentDirection(gameState)]
    if action == reverse:
      penalty -= reverseWeight
    return penalty

  def _rememberPosition(self, gameState):
    # 각 에이전트가 최근 자기 위치를 기억해 2~3칸 왕복 루프를 감지한다.
    # replay에서 확인된 국경 상하 반복은 현재 방향만 보면 합리적인 행동처럼 보이므로,
    # 몇 턴의 위치 문맥을 함께 봐야 끊을 수 있다.
    pos = gameState.getAgentState(self.index).getPosition()
    if pos is None:
      return
    self.recentPositions.append(nearestPoint(pos))
    if len(self.recentPositions) > 12:
      self.recentPositions = self.recentPositions[-12:]

  def _loopPositions(self):
    # 최근 6~8번의 자기 턴이 아주 좁은 영역에 갇혀 있으면 루프로 본다.
    # 두 칸 왕복뿐 아니라 경계선 주변 3~4칸 흔들림도 잡는다.
    recent = self.recentPositions[-8:]
    if len(recent) < 6:
      return set()

    unique = set(recent)
    if len(unique) <= 2:
      return unique

    if len(unique) <= 4:
      xs = [p[0] for p in unique]
      ys = [p[1] for p in unique]
      confined = (max(xs) - min(xs)) + (max(ys) - min(ys)) <= 4
      repeatLoad = sum(recent.count(p) - 1 for p in unique)
      repeated = max(recent.count(p) for p in unique) >= 3 or repeatLoad >= 3
      if confined and repeated:
        return unique

    return set()

  def _entryAttackInfo(self, gameState, successor, pos, food):
    # 홈 경계에서 적진으로 넘어가는 순간에는 여러 위험 벌점이 동시에 걸린다.
    # 가까운 food로 이어지는 진입이라면 별도 보상을 줘 경계선에서 멈추지 않게 한다.
    oldState = gameState.getAgentState(self.index)
    newState = successor.getAgentState(self.index)
    if oldState.isPacman or not newState.isPacman:
      return False, None, 0

    foodDist = self._distanceToClosest(pos, food, limit=8)
    clusterCount = self._foodClusterCount(pos, food)
    return True, foodDist, clusterCount

  def _nearHomeBorder(self, pos, limit=2):
    if not self.homeBorder:
      return False
    return min(manhattanDistance(pos, border)
               for border in self.homeBorder) <= limit

  def _borderLinger(self, gameState):
    # 공격 모드인데 홈 경계 근처에서 오래 머무르면, 좁은 왕복이 아니어도
    # 실제로는 공격을 시작하지 못한 상태다. 이때는 진입 행동을 더 강하게 민다.
    myState = gameState.getAgentState(self.index)
    if myState.isPacman:
      return False
    recent = self.recentPositions[-10:]
    if len(recent) < 8:
      return False
    nearCount = sum(1 for pos in recent if self._nearHomeBorder(pos, limit=2))
    return nearCount >= 7

  def _loopEscapeTarget(self, gameState):
    # 국경 근처에서 같은 칸만 반복하면 같은 입구를 고집하지 않고
    # 위쪽/아래쪽의 다른 home border 지점으로 빠져 재진입을 시도한다.
    loopPositions = self._loopPositions()
    if not loopPositions or not self.homeBorder:
      return None

    ys = [p[1] for p in loopPositions]
    avgY = sum(ys) / float(len(ys))
    candidates = [
      p for p in self.homeBorder
      if min(manhattanDistance(p, loop) for loop in loopPositions) >= 3
    ]
    if not candidates:
      return None

    high = [p for p in candidates if p[1] > avgY]
    low = [p for p in candidates if p[1] < avgY]
    preferHigh = ((gameState.data.timeleft // 80 + self.teamOrder) % 2 == 0)
    preferred = high if preferHigh else low
    if not preferred:
      preferred = low if preferHigh else high
    if not preferred:
      preferred = candidates

    myPos = nearestPoint(gameState.getAgentState(self.index).getPosition())
    return min(preferred, key=lambda p: self.getMazeDistance(myPos, p))

  def _antiLoopValue(self, gameState, successor, action, pos, mode):
    # 반복 칸으로 다시 들어가는 행동은 강하게 깎고, 루프 밖으로 나가는 행동은
    # 작게 보상한다. 단, food를 먹거나 실제 침입자를 추격하는 행동은 방해하지 않는다.
    loopPositions = self._loopPositions()
    if not loopPositions:
      return 0

    oldState = gameState.getAgentState(self.index)
    newState = successor.getAgentState(self.index)
    if oldState.isPacman and not newState.isPacman:
      oldPos = nearestPoint(oldState.getPosition())
      ghosts = self._visibleGhosts(successor)
      dangerousReturn = any(
        ghost.scaredTimer <= 2 and
        self.getMazeDistance(oldPos, ghost.getPosition()) <= 2
        for ghost in ghosts
      )
      if dangerousReturn:
        return 0

    if mode == 'offense':
      oldFood = len(self.getFood(gameState).asList())
      newFood = len(self.getFood(successor).asList())
      if newFood < oldFood:
        return 0
    elif self._visibleInvaders(successor):
      return 0

    repeated = pos in loopPositions
    repeatCount = self.recentPositions[-10:].count(pos)
    if mode == 'offense':
      if repeated:
        return -(260 + repeatCount * 45)
      return 80

    if repeated:
      return -(140 + repeatCount * 35)
    return 45

  def _adaptiveDeadEndTrapValue(self, gameState, successor, action,
                                pos, dangerous):
    # Adaptive 공격수 전용 안전장치.
    # v1전 replay에서 food를 먹은 뒤 dead-end 끝에 멈춰 있다가 ghost가
    # 출구를 막으며 +3 kill 점수를 내주는 패턴이 반복됐다.
    myState = successor.getAgentState(self.index)
    if not myState.isPacman:
      return 0

    depth = self.deadEndDepth.get(pos, 0)
    if not depth:
      return 0

    oldFood = len(self.getFood(gameState).asList())
    newFood = len(self.getFood(successor).asList())
    ateFood = newFood < oldFood
    value = 0

    if not ateFood:
      # dead-end food를 이미 먹었거나 현재 칸에 더 이상 이득이 없으면
      # 멈추지 말고 출구 쪽으로 빠져야 한다.
      value -= 850 + depth * 260
      if action == Directions.STOP:
        value -= 650
      if myState.numCarrying > 0:
        value -= min(myState.numCarrying, 4) * 220

    if dangerous:
      ghostDist = min(self.getMazeDistance(pos, g.getPosition())
                      for g in dangerous)
      if ghostDist <= depth + 5:
        value -= (depth + 6 - ghostDist) * 520
        if ateFood:
          value -= 1200
      if ghostDist <= 2:
        value -= 2000

    return value

  def _adaptiveEnemyReturnThreatValue(self, successor, pos):
    # 상대 Pacman이 경계에서 자기 진영으로 돌아오는 순간 ghost가 된다.
    # replay상 우리 Pacman이 그 귀환 칸에 서 있다가 바로 잡히는 패턴이 있었다.
    myState = successor.getAgentState(self.index)
    if not myState.isPacman:
      return 0

    value = 0
    enemyPacmen = [enemy for enemy in self._visibleEnemies(successor)
                   if enemy.isPacman and enemy.getPosition() is not None]
    for enemy in enemyPacmen:
      if enemy.scaredTimer > 1:
        continue
      enemyPos = nearestPoint(enemy.getPosition())
      returnSquares = []
      for neighbor in Actions.getLegalNeighbors(enemyPos, self.walls):
        if self.red:
          enemyHome = neighbor[0] >= self.width / 2
        else:
          enemyHome = neighbor[0] < self.width / 2
        if enemyHome:
          returnSquares.append(neighbor)

      if not returnSquares:
        continue

      returnDist = min(self.getMazeDistance(pos, square)
                       for square in returnSquares)
      enemyDist = self.getMazeDistance(pos, enemyPos)
      if returnDist == 0:
        value -= 5200 + min(myState.numCarrying, 4) * 900
      elif returnDist == 1 and enemyDist <= 2:
        value -= 1500 + min(myState.numCarrying, 4) * 260

    return value

  def _tacticalSafetyValue(self, successor, action, pos,
                           dangerous, capsuleDist):
    # 8단계 tactical safety check.
    # 모든 행동에 깊은 탐색을 넣지 않고, visible ghost가 실제로 가까울 때만
    # escape route와 다음 턴 trap 가능성을 근사적으로 본다.
    myState = successor.getAgentState(self.index)
    if not myState.isPacman or not dangerous:
      return 0

    ghostDistances = [
      self.getMazeDistance(pos, ghost.getPosition())
      for ghost in dangerous
      if ghost.getPosition() is not None
    ]
    if not ghostDistances:
      return 0

    ghostDist = min(ghostDistances)
    deadDepth = self.deadEndDepth.get(pos, 0)
    trigger = (
      ghostDist <= 4 or
      deadDepth > 0 or
      myState.numCarrying >= 2 or
      (capsuleDist is not None and capsuleDist <= 4)
    )
    if not trigger:
      return 0

    neighbors = [
      neighbor for neighbor in Actions.getLegalNeighbors(pos, self.walls)
      if neighbor != pos
    ]
    safeExits = 0
    bestEscape = 999
    for neighbor in neighbors:
      nearestGhost = min(self.getMazeDistance(neighbor, ghost.getPosition())
                         for ghost in dangerous)
      bestEscape = min(bestEscape, nearestGhost)
      if nearestGhost > 2:
        safeExits += 1

    value = 0
    carrying = min(myState.numCarrying, 5)
    if ghostDist <= 1:
      value -= 7000 + carrying * 900
    elif ghostDist == 2 and safeExits == 0:
      value -= 4200 + carrying * 650
    elif ghostDist <= 3 and safeExits <= 1:
      value -= 1400 + carrying * 320

    if deadDepth and ghostDist <= deadDepth + 3:
      value -= deadDepth * (360 + carrying * 90)
      if action == Directions.STOP:
        value -= 900

    if bestEscape <= 1 and ghostDist <= 3:
      value -= 1800 + carrying * 300

    if capsuleDist is not None and ghostDist <= 4:
      if capsuleDist < ghostDist:
        value += (ghostDist - capsuleDist) * 260
      elif safeExits == 0:
        value -= 900

    if carrying >= 2 and ghostDist <= 4:
      value -= self._distanceToHome(pos) * carrying * 18

    return value

  def _died(self, gameState, successor):
    # successor에서 시작 위치로 돌아왔으면 방금 잡힌 것으로 보고 큰 벌점을 준다.
    oldState = gameState.getAgentState(self.index)
    newState = successor.getAgentState(self.index)
    oldPos = oldState.getPosition()
    newPos = newState.getPosition()
    return (oldState.isPacman and oldPos != self.start and
            newPos == self.start and not newState.isPacman)

  def _offenseFoodTargets(self, successor):
    # lane이 지정된 실험 전략에서는 북쪽/남쪽 food를 나눠 두 공격수가
    # 같은 목표에 몰리지 않도록 한다. 최종 AdaptiveAgent는 lane을 쓰지 않는다.
    food = self.getFood(successor).asList()
    if self.lane == 'north':
      laneFood = [p for p in food if p[1] >= self.height / 2.0]
      return laneFood or food
    if self.lane == 'south':
      laneFood = [p for p in food if p[1] < self.height / 2.0]
      return laneFood or food
    return food

  def _styleModifierActive(self, gameState, style):
    # 분류 결과가 있어도 공격 weight를 바로 바꾸지는 않는다.
    # baseline 같은 단순 팀을 과하게 오분류하면 승률이 흔들리므로,
    # 실제 손실/정체/위험 신호가 같이 있을 때만 7단계 보정을 켠다.
    opponentProfile = self.memory.get('opponentProfile', {})
    scores = opponentProfile.get('styleScores', {})
    if style == STYLE_UNKNOWN or style not in scores:
      return False

    bestScore = scores.get(style, 0)
    secondScore = max(
      [score for name, score in scores.items() if name != style] or [0])
    confidence = bestScore - secondScore
    recentFoodLoss = sum(
      count for _, count in opponentProfile.get('recentDefendingFoodLoss', []))
    recentCapsuleLoss = sum(
      count for _, count in opponentProfile.get('recentCapsuleLoss', []))
    score = self.getScore(gameState)

    if style == STYLE_DOUBLE_ATTACK:
      return recentFoodLoss >= 1 and confidence >= 0.8
    if style == STYLE_FOOD_RUSH:
      return recentFoodLoss >= 2 or (
        opponentProfile.get('defendingFoodLost', 0) >= 3 and score < 0)
    if style == STYLE_CAPSULE_RUSH:
      return recentCapsuleLoss > 0 or (
        opponentProfile.get('defendingCapsulesLost', 0) > 0)
    if style == STYLE_HARD_DEFENSE:
      return (confidence >= 1.0 and score <= 2 and
              gameState.data.timeleft < 900 and self._borderLinger(gameState))
    if style == STYLE_AMBUSH:
      return opponentProfile.get('ourDeaths', 0) > 0 and confidence >= 0.5
    if style == STYLE_PASSIVE:
      return confidence >= 1.2 and score < 0 and gameState.data.timeleft < 500
    return False

  def _effectiveOffenseProfile(self, gameState, profile):
    # 실험용 Balanced/Pressure profile에는 style 보정을 적용하지 않는다.
    # 최종 Adaptive profile만 보정해 기존 비교용 팀의 의미를 유지한다.
    if profile is not self.OFFENSE_ADAPTIVE:
      return profile, STYLE_UNKNOWN

    style = self._opponentStyle()
    if not self._styleModifierActive(gameState, style):
      return profile, STYLE_UNKNOWN

    multipliers = self.STYLE_OFFENSE_MULTIPLIERS.get(style)
    if not multipliers:
      return profile, style

    adjusted = profile.copy()
    for key, multiplier in multipliers.items():
      adjusted[key] = profile[key] * multiplier
    return adjusted, style

  def _styleOffenseAdjustment(self, gameState, successor, pos, food,
                              capsuleDist, dangerous, entryAttack,
                              borderLinger, style):
    # weight 배율만으로 표현하기 어려운 상황별 작은 보정이다.
    # 큰 정책 전환은 _shouldDefend()와 다음 단계 safety/endgame에 맡긴다.
    if style == STYLE_UNKNOWN:
      return 0

    myState = successor.getAgentState(self.index)
    foodDist = self._distanceToClosest(pos, food, limit=8)
    homeDist = self._distanceToHome(pos)
    value = 0

    if style == STYLE_DOUBLE_ATTACK:
      # 둘 다 들어오는 상대에게는 2개 이상 들고 오래 머물지 않는다.
      if myState.isPacman and myState.numCarrying >= 2:
        value -= homeDist * 14
      elif entryAttack:
        value += 70

    elif style == STYLE_FOOD_RUSH:
      # food race에서는 우리도 가까운 cluster를 먹어야 한다.
      if foodDist is not None:
        value -= min(foodDist, 8) * 2
      if myState.isPacman:
        value += min(self._foodClusterCount(pos, food), 4) * 30
        if myState.numCarrying >= 3:
          value -= homeDist * 10

    elif style == STYLE_CAPSULE_RUSH:
      # capsule을 많이 쓰는 상대에게는 우리 공격 capsule도 더 자주 활용한다.
      if capsuleDist is not None and capsuleDist <= 8:
        value -= capsuleDist * 5
      if myState.isPacman and myState.numCarrying >= 2:
        value -= homeDist * 7

    elif style == STYLE_HARD_DEFENSE:
      # 입구를 지키는 상대는 food 압박과 capsule 우회를 동시에 본다.
      if foodDist is not None:
        value -= min(foodDist, 8)
      if not dangerous:
        if entryAttack:
          value += 70
        if borderLinger and not myState.isPacman and self._nearHomeBorder(pos):
          value -= 80

    elif style == STYLE_AMBUSH:
      # ambush 상대로는 carrying 상태에서 귀환을 더 중시하고 dead-end를 더 싫어한다.
      deadDepth = self.deadEndDepth.get(pos, 0)
      if deadDepth:
        value -= deadDepth * 70
      if myState.isPacman and myState.numCarrying > 0:
        value -= homeDist * 12
      if entryAttack and dangerous:
        value -= 120

    elif style == STYLE_PASSIVE:
      # 소극적인 상대는 안전 여유가 있으므로 food 소거와 깊은 침투를 더 밀어준다.
      if foodDist is not None:
        value -= min(foodDist, 8) * 2
      if not dangerous:
        if myState.isPacman:
          value += self._enemyDepth(pos) * 3
        if entryAttack:
          value += 80

    return value

  def _endgameOffenseValue(self, gameState, successor, pos, food,
                           capsuleDist, dangerous):
    # 10단계 endgame policy.
    # 마지막 500 tick 안에서는 "조금 더 좋은 feature"보다 점수 상황에 따른
    # 명시 정책이 더 안정적이다. 큰 전환은 _shouldDefend()가 맡고,
    # 여기서는 공격 행동의 귀환/압박 방향만 보정한다.
    timeleft = gameState.data.timeleft
    if timeleft > 420:
      return 0

    score = self.getScore(gameState)
    myState = successor.getAgentState(self.index)
    carrying = myState.numCarrying
    foodLeft = len(food)
    homeDist = self._distanceToHome(pos)
    value = 0

    if myState.isPacman:
      # 들고 있는 food가 동점/역전/리드 보존에 충분하면 늦기 전에 귀환한다.
      if carrying > 0:
        returnPressure = 0
        if timeleft < 340 and (
            score + carrying >= 4 or carrying >= max(4, -score + 2)):
          returnPressure += 34 + carrying * 18
        if timeleft < 260:
          returnPressure += 26 + carrying * 14
        if score >= 4 and timeleft < 300:
          returnPressure += 18 + carrying * 8
        value -= homeDist * returnPressure

      # 이기고 있으면 ghost 근처에서 불필요한 후반 교전을 피한다.
      if score >= 4 and timeleft < 300 and dangerous:
        ghostDist = min(self.getMazeDistance(pos, ghost.getPosition())
                        for ghost in dangerous)
        value -= max(0, 5 - ghostDist) * 420

      # 지고 있으면 집으로 너무 빨리 돌아가기보다 가까운 cluster를 더 본다.
      if score <= -4 and timeleft < 320 and foodLeft > 2:
        foodDist = self._distanceToClosest(pos, food, limit=8)
        if foodDist is not None:
          value -= foodDist * 7
        value += min(self._foodClusterCount(pos, food), 5) * 80
        if capsuleDist is not None:
          value -= capsuleDist * 18

      if foodLeft <= 2 and score >= 0 and carrying > 0:
        value -= homeDist * 38
    else:
      # 지거나 동점인 후반에는 홈에서 맴도는 행동보다 진입/캡슐을 밀어준다.
      if score <= -3 and timeleft < 320 and foodLeft > 2:
        foodDist = self._distanceToClosest(pos, food, limit=8)
        if foodDist is not None:
          value -= foodDist * 8
        if capsuleDist is not None:
          value -= capsuleDist * 14
        if self._nearHomeBorder(pos, limit=2):
          value += 180

    return value

  def evaluateOffense(self, gameState, action, profile):
    # 공격 평가는 "점수 획득 + food 접근 + capsule 활용 - 사망 위험"의 조합이다.
    adaptiveProfile = profile is self.OFFENSE_ADAPTIVE
    profile, offenseStyle = self._effectiveOffenseProfile(gameState, profile)
    successor = self.getSuccessor(gameState, action)
    myState = successor.getAgentState(self.index)
    pos = myState.getPosition()
    pos = nearestPoint(pos)
    riskOn = self._riskOn(gameState)

    value = self.getScore(successor) * profile['score']
    if self._died(gameState, successor):
      if riskOn:
        value -= 9800
      else:
        value -= 12000

    # 남은 food 수를 줄이는 행동을 가장 강하게 선호한다.
    food = self._offenseFoodTargets(successor)
    value -= len(food) * profile['foodLeft']
    foodDist = self._distanceToClosest(pos, food, limit=10)
    if foodDist is not None:
      value -= foodDist * profile['foodDist']
    enteredEnemy, entryFoodDist, entryCluster = self._entryAttackInfo(
      gameState, successor, pos, food)
    borderLinger = self._borderLinger(gameState)
    entryRange = 12 if borderLinger else 6
    entryAttack = (
      enteredEnemy and entryFoodDist is not None and entryFoodDist <= entryRange)
    if entryAttack:
      value += 430 + max(0, 6 - entryFoodDist) * 75
      value += min(entryCluster, 4) * 45
      if self._loopPositions() or borderLinger:
        value += 520
    elif borderLinger and not myState.isPacman and self._nearHomeBorder(pos):
      value -= 420

    capsules = self.getCapsules(successor)
    capsuleDist = self._exactDistanceToClosest(pos, capsules)

    # 보이는 적 ghost가 위험한 상태면 거리별로 큰 벌점을 준다.
    # capsule이 가까우면 회피 대신 capsule을 먹는 경로도 고려한다.
    ghosts = self._visibleGhosts(successor)
    dangerous = [g for g in ghosts if g.scaredTimer <= 2]
    oldState = gameState.getAgentState(self.index)
    crossedHome = oldState.isPacman and not myState.isPacman
    if crossedHome and self._nearHomeBorder(pos, limit=1):
      oldPos = nearestPoint(oldState.getPosition())
      escapeNeeded = any(
        self.getMazeDistance(oldPos, g.getPosition()) <= 2 for g in dangerous)
      if not escapeNeeded:
        value -= 420
        if self._loopPositions():
          value -= 500

    if dangerous and myState.isPacman:
      ghostDist = min(self.getMazeDistance(pos, g.getPosition()) for g in dangerous)
      if ghostDist <= 1:
        value -= 11000 if riskOn else 15000
      elif ghostDist == 2:
        if entryAttack:
          value -= 1600 if riskOn else 2300
        else:
          value -= 2200 if riskOn else 3000
      elif ghostDist == 3:
        if entryAttack:
          value -= 350 if riskOn else 650
        else:
          value -= 650 if riskOn else 950
      else:
        value -= max(0, 7 - ghostDist) * 170

      homeDist = self._distanceToHome(pos)
      homeDanger = profile['homeDanger'] * (0.75 if riskOn else 1.0)
      if entryAttack and ghostDist >= 2:
        homeDanger *= 0.6
      value -= homeDist * homeDanger * max(1, 6 - ghostDist)
      if capsuleDist is not None and ghostDist <= 6:
        capsuleWeight = profile['capsuleDist'] + profile['capsuleThreatBonus']
        if riskOn:
          capsuleWeight += 22
        value -= capsuleDist * capsuleWeight
    elif capsuleDist is not None:
      capsuleWeight = profile['capsuleDist'] + (12 if riskOn else 0)
      value -= capsuleDist * capsuleWeight

    value += self._scaredGhostChaseValue(
      gameState, successor, pos, food, riskOn)

    if dangerous:
      ghostDist = min(self.getMazeDistance(pos, g.getPosition()) for g in dangerous)
      deadDepth = self.deadEndDepth.get(pos, 0)
      if deadDepth and ghostDist <= deadDepth + 2 and not riskOn:
        value -= deadDepth * profile['deadEnd']
    if adaptiveProfile:
      value += self._adaptiveDeadEndTrapValue(
        gameState, successor, action, pos, dangerous)
      value += self._adaptiveEnemyReturnThreatValue(successor, pos)
      value += self._tacticalSafetyValue(
        successor, action, pos, dangerous, capsuleDist)

    # 적진 깊이, 남은 시간, 이기고 있는 상황을 반영한다.
    # 시간이 부족하거나 이미 앞서면 무리한 침투보다 귀환을 더 선호한다.
    depthWeight = profile['depth'] + (8 if riskOn else 0)
    value += self._enemyDepth(pos) * depthWeight
    if gameState.data.timeleft < 180 and myState.isPacman:
      value -= self._distanceToHome(pos) * (12 if riskOn else 35)
    if self.getScore(successor) > 6 and myState.isPacman:
      leadHomeWeight = 6 if entryAttack else 12
      value -= self._distanceToHome(pos) * leadHomeWeight
    if riskOn and myState.isPacman:
      clusterCount = self._foodClusterCount(pos, food)
      value += min(clusterCount, 5) * 85
      if clusterCount >= 4:
        value += 260

    if adaptiveProfile:
      value += self._styleOffenseAdjustment(
        gameState, successor, pos, food, capsuleDist, dangerous,
        entryAttack, borderLinger, offenseStyle)
      value += self._endgameOffenseValue(
        gameState, successor, pos, food, capsuleDist, dangerous)

    value += self._antiLoopValue(gameState, successor, action, pos, 'offense')
    escapeTarget = self._loopEscapeTarget(gameState)
    if escapeTarget is not None and not myState.isPacman:
      value -= self.getMazeDistance(pos, escapeTarget) * 9

    value += self._actionPenalty(gameState, action,
                                 profile['stop'], profile['reverse'])
    return value

  def evaluateDefense(self, gameState, action):
    # 수비 평가는 "우리 진영 유지 + invader 추격 + 순찰/캡슐 방어"를 본다.
    successor = self.getSuccessor(gameState, action)
    myState = successor.getAgentState(self.index)
    pos = nearestPoint(myState.getPosition())
    profile = self.DEFENSE_PROFILE

    value = self.getScore(successor) * profile['score']
    if not myState.isPacman:
      value += profile['onDefense']
    else:
      value -= 1500

    invaders = self._visibleInvaders(successor)
    value -= len(invaders) * profile['invaderCount']
    if invaders:
      # invader가 둘 이상이고 상대가 rush 성향이면 두 수비수가 같은 목표에
      # 몰리지 않게 위/아래 침입자를 나눠 맡는다.
      chaseTargets = invaders
      if (self._opponentStyle() in (STYLE_DOUBLE_ATTACK, STYLE_FOOD_RUSH) and
          len(invaders) > 1):
        ordered = sorted(invaders, key=lambda enemy: enemy.getPosition()[1])
        chaseTargets = [ordered[self.teamOrder % len(ordered)]]

      chaseDistances = [self.getMazeDistance(pos, enemy.getPosition())
                        for enemy in chaseTargets]
      nearestInvader = min(chaseDistances)
      if myState.scaredTimer > 0:
        if nearestInvader <= 2:
          value -= 7000
        value += nearestInvader * 80
      else:
        value -= nearestInvader * profile['invaderDist']
    else:
      # invader가 보이지 않으면 최근 먹힌 food나 중앙 순찰 지점으로 이동한다.
      target = self._defenseTarget(successor)
      if target is not None:
        value -= self.getMazeDistance(pos, target) * profile['patrolDist']

    capsules = self.getCapsulesYouAreDefending(successor)
    if capsules and not invaders:
      capsuleDist = self._exactDistanceToClosest(pos, capsules)
      if capsuleDist is not None:
        value -= capsuleDist * profile['capsuleGuard']

    value += self._antiLoopValue(gameState, successor, action, pos, 'defense')

    value += self._actionPenalty(gameState, action,
                                 profile['stop'], profile['reverse'])
    return value

  def _defenseTarget(self, gameState):
    # 최근 먹힌 food가 있으면 그 위치를 우선 확인한다.
    lastEaten = self.memory.get('lastEaten')
    if lastEaten is not None:
      return lastEaten

    inferredTarget = self._inferredInvaderTarget(gameState)
    if inferredTarget is not None:
      return inferredTarget

    style = self._opponentStyle()
    if style in (STYLE_DOUBLE_ATTACK, STYLE_FOOD_RUSH):
      foodTarget = self._defensiveFoodClusterTarget(gameState)
      if foodTarget is not None:
        return foodTarget

    capsules = self.getCapsulesYouAreDefending(gameState)
    if capsules:
      # 우리 capsule은 뺏기면 큰 위험이므로, 침입자가 보이지 않을 때도 지킬 가치가 있다.
      if style == STYLE_CAPSULE_RUSH:
        return self._defensiveCapsuleTarget(gameState, capsules)
      return random.choice(capsules)

    if not self.patrolPoints:
      return self.start
    index = (gameState.data.timeleft // 30 + self.teamOrder) % len(self.patrolPoints)
    return self.patrolPoints[index]

  def _inferredInvaderTarget(self, gameState):
    # noisy distance와 최근 food/capsule 소실 이벤트로 보이지 않는 침입자의
    # 가능한 위치를 추정한다. 후보가 너무 넓으면 오히려 순찰을 방해하므로
    # 최근 사건이 있거나 후보가 충분히 좁을 때만 수비 target으로 사용한다.
    profile = self.memory.get('opponentProfile')
    if profile is None:
      return None

    possible = profile.get('possiblePositions', {})
    events = profile.get('recentInferenceEvents', [])
    style = profile.get('style', STYLE_UNKNOWN)
    activeStyle = style in (
      STYLE_DOUBLE_ATTACK, STYLE_FOOD_RUSH, STYLE_CAPSULE_RUSH)
    now = gameState.data.timeleft
    recentEvents = [
      event for event in events
      if event['timeleft'] - now <= 160
    ]

    candidates = []
    for enemyIndex in self.getOpponents(gameState):
      enemy = gameState.getAgentState(enemyIndex)
      pos = enemy.getPosition()
      if pos is not None:
        continue

      enemyPositions = {
        p for p in possible.get(enemyIndex, set())
        if self._isHome(p)
      }
      if not enemyPositions:
        continue

      if len(enemyPositions) > 55 and not recentEvents and not activeStyle:
        continue
      candidates.extend((enemyIndex, p, len(enemyPositions))
                        for p in enemyPositions)

    if not candidates:
      return None

    defending = self.getFoodYouAreDefending(gameState).asList()
    capsules = self.getCapsulesYouAreDefending(gameState)
    myPos = nearestPoint(gameState.getAgentState(self.index).getPosition())
    scored = []
    for enemyIndex, pos, spread in candidates:
      score = 0
      if defending:
        foodDist = min(manhattanDistance(pos, food) for food in defending)
        score += max(0, 8 - foodDist) * 3.0
      if capsules:
        capsuleDist = min(manhattanDistance(pos, capsule)
                          for capsule in capsules)
        score += max(0, 8 - capsuleDist) * 4.0
      for event in recentEvents:
        eventDist = manhattanDistance(pos, event['pos'])
        eventWeight = 5.0 if event.get('enemy') == enemyIndex else 2.0
        score += max(0, 10 - eventDist) * eventWeight
      score += min(self._homeDepth(pos), 5) * 0.8
      score += max(0, 45 - spread) * 0.12
      score -= manhattanDistance(myPos, pos) * 0.25
      scored.append((score, pos))

    if not scored:
      return None

    bestScore, bestPos = max(scored)
    if bestScore < 7.5 and not recentEvents:
      return None
    return bestPos

  def _defensiveFoodClusterTarget(self, gameState):
    # FOOD_RUSH 상대에게 capsule만 지키면 food가 연쇄로 털린다.
    # 방어 food 중 밀집도가 높고 중앙 침입로와 가까운 지점을 우선 막는다.
    defending = self.getFoodYouAreDefending(gameState).asList()
    if not defending:
      return None

    scored = []
    for food in defending:
      cluster = sum(1 for other in defending
                    if manhattanDistance(food, other) <= 4)
      borderDist = min(manhattanDistance(food, border)
                       for border in self.homeBorder)
      centerBias = abs(food[1] - self.height / 2.0)
      depth = self._homeDepth(food)
      score = cluster * 4.0 - borderDist * 0.8 - centerBias * 0.15 + depth * 0.6
      scored.append((score, food))
    return max(scored)[1]

  def _defensiveCapsuleTarget(self, gameState, capsules):
    # CAPSULE_RUSH 분류에서는 capsule 자체보다 가까이 접근한 상대 쪽
    # capsule을 먼저 고른다. 관측이 없으면 현재 수비수에게 가까운 capsule을 택한다.
    profile = self.memory.get('opponentProfile', {})
    candidates = []
    now = gameState.data.timeleft
    for stats in profile.get('opponents', {}).values():
      pos = stats.get('lastSeen')
      seenTime = stats.get('lastSeenTime')
      if pos is None or seenTime is None or seenTime - now > 100:
        continue
      for capsule in capsules:
        candidates.append((self.getMazeDistance(pos, capsule), capsule))
    if candidates:
      return min(candidates)[1]

    myPos = nearestPoint(gameState.getAgentState(self.index).getPosition())
    return min(capsules, key=lambda p: self.getMazeDistance(myPos, p))


class BalancedOffense(SmartCaptureAgent):
  # 실험용: 한 명은 공격에 집중한다.
  def evaluateAction(self, gameState, action):
    return self.evaluateOffense(gameState, action, self.OFFENSE_BALANCED)


class BalancedDefense(SmartCaptureAgent):
  # 실험용: 두 번째 에이전트는 기본 수비, 필요 시 공격 보조를 한다.
  def evaluateAction(self, gameState, action):
    invaders = self._visibleInvaders(gameState)
    if self.teamOrder == 1 or invaders or self.memory.get('lastEaten') is not None:
      return self.evaluateDefense(gameState, action)
    return self.evaluateOffense(gameState, action, self.OFFENSE_BALANCED)


class PressureNorth(SmartCaptureAgent):
  # 실험용: 북쪽 food를 우선 공략하는 압박형 공격수.
  def __init__(self, index):
    SmartCaptureAgent.__init__(self, index, lane='north')

  def evaluateAction(self, gameState, action):
    return self.evaluateOffense(gameState, action, self.OFFENSE_PRESSURE)


class PressureSouth(SmartCaptureAgent):
  # 실험용: 남쪽 food를 우선 공략하는 압박형 공격수.
  def __init__(self, index):
    SmartCaptureAgent.__init__(self, index, lane='south')

  def evaluateAction(self, gameState, action):
    return self.evaluateOffense(gameState, action, self.OFFENSE_PRESSURE)


class AdaptiveAgent(SmartCaptureAgent):
  # 최종 기본 전략: 상황에 따라 공격/수비를 전환한다.
  def evaluateAction(self, gameState, action):
    if self._shouldDefend(gameState):
      return self.evaluateDefense(gameState, action)
    return self.evaluateOffense(gameState, action, self.OFFENSE_ADAPTIVE)

  def _shouldDefend(self, gameState):
    score = self.getScore(gameState)
    foodLeft = len(self.getFood(gameState).asList())
    timeleft = gameState.data.timeleft
    style = self._opponentStyle()
    aggressiveStyle = style in (
      STYLE_DOUBLE_ATTACK, STYLE_CAPSULE_RUSH, STYLE_FOOD_RUSH)
    defensiveStyle = style in (STYLE_HARD_DEFENSE, STYLE_PASSIVE)
    doubleAttack = (
      score <= -4 or
      (score < 0 and gameState.data.timeleft < 700) or
      (score == 0 and gameState.data.timeleft < 180)
    )

    # invader가 보이면 더 가까운 팀원이 수비한다.
    # risk-on에서는 두 명이 모두 끌려 내려가지 않도록, 더 먼 agent는 공격을 유지한다.
    invaders = self._visibleInvaders(gameState)
    if invaders:
      myPos = gameState.getAgentState(self.index).getPosition()
      myDist = min(self.getMazeDistance(myPos, enemy.getPosition())
                   for enemy in invaders)
      teammateDistances = []
      for teammate in self.getTeam(gameState):
        if teammate == self.index:
          continue
        teammatePos = gameState.getAgentPosition(teammate)
        if teammatePos is not None:
          teammateDistances.append(
            min(self.getMazeDistance(teammatePos, enemy.getPosition())
                for enemy in invaders))
      bestMate = min(teammateDistances) if teammateDistances else 999
      if timeleft < 280 and score <= -4 and foodLeft > 2:
        if self.teamOrder == 1 and myDist > bestMate + 1:
          return False
        if self.teamOrder == 0 and myDist > 1:
          return False
      if aggressiveStyle and self.teamOrder == 1:
        return True
      if doubleAttack and self.teamOrder == 1 and myDist > bestMate + 1:
        return False
      return myDist <= bestMate or self.teamOrder == 1

    # 지고 있으면 두 번째 팀원도 공격으로 전환해 점수를 만든다.
    # 앞서고 있으면 기본 수비를 유지해 리드를 지킨다.
    if self.memory.get('lastEaten') is not None and self.teamOrder == 1:
      if (not aggressiveStyle and score <= -4 and
          timeleft < 300 and foodLeft > 2):
        return False
      if score >= 4 and timeleft < 300:
        return True
      if aggressiveStyle:
        if score <= -10 and timeleft < 360 and foodLeft > 2:
          return False
        return True
      if defensiveStyle and score <= 1 and foodLeft > 2:
        return False
      if score <= -8 and timeleft < 500 and foodLeft > 2:
        return False
      return True

    if self.teamOrder == 1:
      if score >= 4 and timeleft < 300:
        return True
      if (not aggressiveStyle and score <= -3 and
          timeleft < 320 and foodLeft > 2):
        return False
      if style == STYLE_CAPSULE_RUSH and self.getCapsulesYouAreDefending(gameState):
        if score > -8 or timeleft > 360:
          return True
      if style in (STYLE_DOUBLE_ATTACK, STYLE_FOOD_RUSH):
        if score <= -8 and timeleft < 420 and foodLeft > 2:
          return False
        return True
      if style == STYLE_AMBUSH and score >= -2:
        return True
      if defensiveStyle and score <= 2 and foodLeft > 2:
        return False

    if score >= 7 and timeleft < 220 and self.teamOrder == 0:
      return True
    if doubleAttack and foodLeft > 2:
      return False
    if score < -2 and foodLeft > 2:
      return False
    if score >= 5 and self.teamOrder == 1:
      return True

    return self.teamOrder == 1
