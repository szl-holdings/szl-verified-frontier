"""Quartet product plane (issue #69).

Python backend, typed read-only API, versioned read model, and a thin UI.
The frontend consumes only the backend read model. Nothing here promotes,
signs with a production key, or turns HOLD into PASS.
"""

READ_MODEL_SCHEMA = "szl.quartet.read-model.v1"
