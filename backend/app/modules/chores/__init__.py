"""Chores module: chores, weekly rotation into assignments, completions.

Rotation is a constraint-satisfaction problem. RotationStrategy has three
implementations: backtracking (the core strategy), round-robin and
least-recently-assigned. Effort weights balance total load per member.
"""
