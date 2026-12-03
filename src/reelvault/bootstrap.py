"""Composition root: wires adapters to ports for each process (bot, worker, api).

All dependency injection happens here, so no other module needs to know which
concrete adapter implements a port.
"""
