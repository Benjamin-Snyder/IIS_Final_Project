"""Local server for the GUI: a layer ON TOP of the engine.

The engine still runs headless from the CLI exactly as before; nothing in
engine/ imports this package. See node-engine/README.md ("Server") for the
threading model, the REST API and the WebSocket messages.
"""
