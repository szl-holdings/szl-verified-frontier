"""AST nodes for COFFEE v0.1. Plain dataclasses, no behaviour."""


class Node:
    pass


class ProgramFile(Node):
    def __init__(self):
        self.materials = {}   # name -> Material
        self.stacks = {}      # name -> Stack
        self.bands = {}       # name -> Band
        self.targets = {}     # name -> Target
        self.programs = {}    # name -> ProgramSpec


class Material(Node):
    def __init__(self, name):
        self.name = name
        self.density = None          # kg/m3
        self.sound_speed = None      # m/s
        self.loss_factor = 0.0      # dimensionless, default 0 (lossless)


class Layer(Node):
    def __init__(self, material_name, thickness):
        self.material_name = material_name
        self.thickness = thickness   # m


class Stack(Node):
    def __init__(self, name):
        self.name = name
        self.layers = []             # front to back
        self.backing = None          # "rigid" (v0.1: rigid only)


class Band(Node):
    def __init__(self, name):
        self.name = name
        self.f_min = None            # Hz
        self.f_max = None            # Hz
        self.points = None           # int >= 2


class Target(Node):
    def __init__(self, name):
        self.name = name
        self.absorption_min = None   # dimensionless, (0, 1]


class ProgramSpec(Node):
    def __init__(self, name):
        self.name = name
        self.medium_name = None
        self.stack_name = None
        self.band_name = None
        self.target_name = None
