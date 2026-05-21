import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import BalancedOffense, SmartCaptureAgent


class AmbushDefenseAgent(SmartCaptureAgent):
  def evaluateAction(self, gameState, action):
    return self.evaluateDefense(gameState, action)

  def _defenseTarget(self, gameState):
    if not self.homeBorder:
      return self.start
    centerY = self.height / 2.0
    border = sorted(self.homeBorder, key=lambda p: abs(p[1] - centerY))
    offset = (gameState.data.timeleft // 45 + self.teamOrder) % min(4, len(border))
    return border[offset]


def createTeam(firstIndex, secondIndex, isRed,
               first='BalancedOffense', second='AmbushDefenseAgent'):
  return [BalancedOffense(firstIndex), AmbushDefenseAgent(secondIndex)]
