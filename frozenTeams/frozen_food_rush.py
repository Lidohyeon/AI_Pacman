import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import SmartCaptureAgent


class FoodRushAgent(SmartCaptureAgent):
  FOOD_RUSH_PROFILE = dict(SmartCaptureAgent.OFFENSE_PRESSURE, **{
    'foodLeft': 210,
    'foodDist': 11,
    'homeDanger': 8,
    'deadEnd': 30,
    'depth': 3.0,
    'reverse': 2,
  })

  def evaluateAction(self, gameState, action):
    return self.evaluateOffense(gameState, action, self.FOOD_RUSH_PROFILE)


def createTeam(firstIndex, secondIndex, isRed,
               first='FoodRushAgent', second='FoodRushAgent'):
  return [FoodRushAgent(firstIndex), FoodRushAgent(secondIndex)]
