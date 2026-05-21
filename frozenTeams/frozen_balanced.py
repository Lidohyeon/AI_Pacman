import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import BalancedDefense, BalancedOffense


def createTeam(firstIndex, secondIndex, isRed,
               first='BalancedOffense', second='BalancedDefense'):
  return [BalancedOffense(firstIndex), BalancedDefense(secondIndex)]
