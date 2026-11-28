from bx_py_utils.test_utils.unittest_utils import BaseDocTests

import basic_editor
import dragon32
import misc
import PyDC


class DocTests(BaseDocTests):
    def test_doctests(self):
        self.run_doctests(
            modules=(dragon32, basic_editor, misc, PyDC),
        )
