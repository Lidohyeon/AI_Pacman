import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import AdaptiveAgent


def createTeam(firstIndex, secondIndex, isRed,
               first='AdaptiveAgent', second='AdaptiveAgent'):
  return [AdaptiveAgent(firstIndex), AdaptiveAgent(secondIndex)]
