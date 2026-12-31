"""Kioku Duo Probe: shows and logs what Kioku gets from the phone.

Draws a panel, rulers and the safe area on Anki's deck list and review screen,
and prints every new set of numbers to the log as lines starting with [duo].
It changes nothing in the collection and saves nothing.
"""

from aqt import gui_hooks

from . import probe

gui_hooks.main_window_did_init.append(probe.start)
