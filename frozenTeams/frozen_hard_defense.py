import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import SmartCaptureAgent


class HardDefenseAgent(SmartCaptureAgent):
  def evaluateAction(self, gameState, action):
    score = self.getScore(gameState)
    foodLeft = len(self.getFood(gameState).asList())
    invaders = self._visibleInvaders(gameState)
    if invaders or self.teamOrder == 1 or score >= -5 or foodLeft <= 2:
      return self.evaluateDefense(gameState, action)
    return self.evaluateOffense(gameState, action, self.OFFENSE_BALANCED)


def createTeam(firstIndex, secondIndex, isRed,
               first='HardDefenseAgent', second='HardDefenseAgent'):
  return [HardDefenseAgent(firstIndex), HardDefenseAgent(secondIndex)]
