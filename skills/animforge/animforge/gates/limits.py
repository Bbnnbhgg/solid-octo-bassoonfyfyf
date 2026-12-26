"""The gates' limits and the names they share. README.md says what each gate does with them.

Whose limit wins (the owner, 2026-12-21): a clip they approved (Gold) must pass every gate; when one doesn't, the gate is wrong. So a limit the
the shared checks grade under is taken from their shared checker (vendor\\baker\\rules_check.py), never retyped stricter here.
"""
import re

import rules_check as RC  # noqa: E402

LIMITS = {
    "joints": 0.1,          # studs: limb or head off its Motor6D joint
    "grip": 0.05,           # studs: the tool's grip point off the hand
    "penetration": RC.CLIP, # studs: a part (or tool part) inside another part (near a shared joint is ignored, as rules_check does).
                            # The shared limit, 0.1. It was 0.05 here until 2026-12-22: 24 of the 25 clips the owner had approved failed it
    "foot_slide": 0.1,      # studs: how far a planted sole corner moves during one contact
    "foot_sink": 0.1,       # studs under the floor
    "pop": 20.0,            # degrees in one frame that are 3x the neighbours' turn, when the body does not go with it (measures.pops)
    "seam_jump": 2.0,       # degrees a loop jumps from its last frame into its first
    "seam_speed": 4.0,      # degrees/frame the turning speed changes across a loop's seam (or what cycles.seam allows a fast gait)
    "bake_pos": 0.02,       # studs: a baked KeyframeSequence against the clip's curves
    "bake_rot": 0.5,        # degrees
    "hold_allow": RC.ALLOW, # studs: during a two-handed hold the off arm may sink this deep into the torso, only where no view sees it
    "crease_allow": 0.15,   # studs: R15 knee and hip creases in a deep crouch, only where no view sees it (the owner, 2026-12-21)
    "tool_floor": RC.GROUND,    # studs: any corner of a held tool under the floor (shared rule 9; a GroundHit marker excuses it)
    "edge_side": 100.0,     # degrees: while a bladed tool sweeps, its cutting edge faces the way it moves (over 90 = the back leads)
    "air_pos": 0.1,         # studs: a prop in the air off its true flight (a parabola from the hand that threw it)
    "air_rot": 5.0,         # degrees: and off its even spin
}
AIM = {"penetration": 0.05}         # what AnimForge's own clips aim for (the owner's first brief): over it the row says so, but it is no FAIL

CREASE = re.compile(r"^(Left|Right)UpperLeg / \1LowerLeg$|^(Left|Right)LowerLeg / \2UpperLeg$|"
                    r"^(Upper|Lower)Torso / (Left|Right)UpperLeg$|^(Left|Right)UpperLeg / (Upper|Lower)Torso$")
CONTACT_MARKERS = ("FootL", "FootR", "Land")
STRIKE_MARKERS = ("Hit", "Release")      # a blow or a shot / throw: smoothness and pops spare the 2 frames round it (as rules_check does)
LEG_JOINT = re.compile(r"Hip|Knee|Ankle", re.I)

# a pop is one limb jumping by itself. These say when the body goes with it (measures.pops)
POP_RATIO = 3.0
POP_BODY = (0.25, 15.0)     # the torso travels this far (studs) or turns this much (degrees) in the same frame: the whole body bursts
POP_LEGS = 15.0             # both legs turn this much in the same frame: a push-off or a touchdown
POP_MAX = 100.0             # degrees: no joint turns more than this in one frame, whatever the body does (outside a Hit)
FADE_IN = 0.1               # seconds: Roblox blends a one-shot in over this, so a step in its first frames never shows

# what a clip's "allow" list (from its spec) lets it go past, because the move clearly calls for it (docs/RULES.md "Limits"). Always
# said in the row ("allowed"), never silent. Anything else a move needs stays a FAIL with the spec's "conflicts" reason ("kept").
ALLOW_TAGS = {"lean": "the move bends, falls, rolls, flips or lies down", "limits": "the move needs a pose past a limit (said in the triage)",
              "spin": "the body turns a whole turn: while it faces away the head is judged against the torso, not the lane"}
SPIN_TURN, SPIN_AWAY = 300.0, 30.0       # degrees: a clip whose torso turns this far spins; it faces away past this

# the shared appeal items were written for hard landings and whole-body clips (appeal.py)
HARD_LANDING = re.compile(r"hard|heavy|slam|crash", re.I)
LIGHT_LAND = {"R6": 0.2, "R15": 0.32}    # studs: an ordinary landing still drops 40% of a hard one's 0.5 / 0.8
LIGHT_HOLD = 2.0                         # frames it stays down
PART_MOVES = 15.0                        # degrees: a clip for part of the body turns a joint of that part at least this far
