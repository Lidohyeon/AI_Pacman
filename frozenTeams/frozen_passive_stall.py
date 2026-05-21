import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import SmartCaptureAgent


class PassiveStallAgent(SmartCaptureAgent):
  def evaluateAction(self, gameState, action):
    score = self.getScore(gameState)
    invaders = self._visibleInvaders(gameState)
    if invaders or self.teamOrder == 1 or score >= 0:
      return self.evaluateDefense(gameState, action)
    return self.evaluateOffense(gameState, action, self.OFFENSE_BALANCED)


def createTeam(firstIndex, secondIndex, isRed,
               first='PassiveStallAgent', second='PassiveStallAgent'):
  return [PassiveStallAgent(firstIndex), PassiveStallAgent(secondIndex)]
