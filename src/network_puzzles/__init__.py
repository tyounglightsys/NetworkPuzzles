import argparse
import gettext
import logging
import sys

from network_puzzles.vars import APP_TITLE, DATA_DIR, Session

__version__ = "0.1.0rc2"

localedir = DATA_DIR / "resources" / "locale"
t_en = gettext.translation(
    APP_TITLE.lower(),
    localedir=localedir,
    fallback=True,
    languages=["en"],
)
t_fr = gettext.translation(
    APP_TITLE.lower(),
    localedir=localedir,
    fallback=True,
    languages=["fr", "en"],
)

session = Session()
match session.lang:
    case "FR":
        t_fr.install()  # puts "_" func into global namespace
    case _:
        t_en.install()


argparser = argparse.ArgumentParser(prog=APP_TITLE)
argparser.add_argument("-d", "--debug", action="store_true", help="show debug output")
argparser.add_argument(
    "-f",
    "--filename",
    type=str,
    help="specify a different starting level instead of the default",
)
argparser.add_argument(
    "-v", "--verbose", action="store_true", help="show verbose output"
)

args, unknown_args = argparser.parse_known_args()
log_level = logging.WARNING
if "unittest" in sys.argv or "-m" in sys.argv:
    log_level = logging.CRITICAL
if args.verbose:
    log_level = logging.INFO
if args.debug:
    log_level = logging.DEBUG
if args.filename:
    session.startinglevel = args.filename
    session.history.append(f"load {args.filename}")

logging.basicConfig(
    level=log_level,
    format="%(levelname)s:%(name)s:%(lineno)s:%(message)s",
)
logger = logging.getLogger(__name__)
logger.setLevel(log_level)

logger.debug("App: log_level=%s", log_level)
logger.debug("App: sys.argv=%s", sys.argv)
logger.info("App: system locale: %s", session.locale)
logger.info("App: UI language: %s", session.lang)
