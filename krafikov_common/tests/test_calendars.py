from datetime import date

from odoo.tests import BaseCase, tagged

from odoo.addons.krafikov_common.lib.calendars import to_gregorian


@tagged('post_install', '-at_install')
class TestCalendars(BaseCase):

    def test_calendars(self):
        for arguments, expected in [
            # New year of 2016 and 2019; 2015 was a leap year, so 2016 began a day later.
            (('ethiopian', 2016, 1, 1), date(2023, 9, 12)),
            (('ethiopian', 2019, 1, 1), date(2026, 9, 11)),
            (('ethiopian', 2015, 13, 6), date(2023, 9, 11)),
            (('hijri', 1447, 9, 1), date(2026, 2, 18)),
            (('minguo', 115, 12, 31), date(2026, 12, 31)),
        ]:
            self.assertEqual(to_gregorian(*arguments), expected)
        for arguments in [('ethiopian', 2016, 13, 6), ('ethiopian', 2016, 14, 1), ('hijri', 1447, 13, 1), ('x', 1, 1, 1), ('minguo', 10 ** 30, 1, 1)]:
            with self.assertRaises(ValueError):
                to_gregorian(*arguments)
