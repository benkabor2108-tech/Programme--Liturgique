import unittest
import re
from datetime import datetime
from attendance_report import attendance_pdf_bytes

class AttendancePdfLayoutTests(unittest.TestCase):
    def test_full_january_cycle_one_page(self):
        fr = [f"F{i}" for i in range(1,13)]
        mo = [f"M{i}" for i in range(1,12)]
        codes = fr + mo
        names = {code: f"Lecteur de contrôle {code}" for code in codes}
        state = {"roster":{"FR":fr,"MO":mo},"names":names,"attendance":{}}
        for day in ("2026-11-21","2026-11-28","2026-12-05","2026-12-12"):
            state["attendance"][day] = {"date":day,"members":codes,"names":names,
                "statuses":{code: ("P","J","A")[i%3] for i,code in enumerate(codes)}}
        pdf = attendance_pdf_bytes(state,2027,1,datetime(2026,12,17))
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b",pdf)),1)
        self.assertRegex(pdf,rb"/MediaBox\s*\[\s*0\s+0\s+841\.\d+\s+595\.\d+\s*\]")
