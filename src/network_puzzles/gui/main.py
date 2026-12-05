"""Run the GUI App"""

import sys


def main():
    from network_puzzles.gui import NetworkPuzzlesApp
    from network_puzzles.ui import GUI

    try:
        GUI(kivyapp=NetworkPuzzlesApp).run()
    except KeyboardInterrupt:
        print()
        sys.exit()
