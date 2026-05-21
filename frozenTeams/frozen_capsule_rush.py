import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import BalancedDefense, SmartCaptureAgent


class CapsuleRushAgent(SmartCaptureAgent):
  CAPSULE_RUSH_PROFILE = dict(SmartCaptureAgent.OFFENSE_PRESSURE, **{
    'capsuleDist': 24,
    'capsuleThreatBonus': 30,
    'foodLeft': 120,
    'homeDanger': 10,
  })

  def evaluateAction(self, gameState, action):
    return self.evaluateOffense(gameState, action, self.CAPSULE_RUSH_PROFILE)


def createTeam(firstIndex, secondIndex, isRed,
               first='CapsuleRushAgent', second='BalancedDefense'):
  return [CapsuleRushAgent(firstIndex), BalancedDefense(secondIndex)]
