import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from _frozen_core import PressureNorth, PressureSouth


def createTeam(firstIndex, secondIndex, isRed,
               first='PressureNorth', second='PressureSouth'):
  return [PressureNorth(firstIndex), PressureSouth(secondIndex)]
