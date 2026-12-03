import logging

from kivy.uix.dropdown import DropDown

from network_puzzles import session
from network_puzzles.gui.popups import AppRestartPopup
from network_puzzles.vars import USER_DATA_DIR

langfile = USER_DATA_DIR / "lang.txt"
logger = logging.getLogger(__name__)


class LangDropDown(DropDown):
    @property
    def app(self):
        return session.app

    def set_language(self, lang):
        logger.debug("Dropdown: self.dismiss_on_select=%s", self.dismiss_on_select)
        logger.debug("Dropdown: self.auto_dismiss=%s", self.auto_dismiss)
        logger.info("App: User chose UI language: %s", lang)
        langfile.touch()
        if self.app.root.ids.lang.text != lang:
            langfile.write_text(lang)
            AppRestartPopup().open()
        self.dismiss()
