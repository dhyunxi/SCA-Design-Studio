"""T1 gauge accepts the target and rejects the wrong through diameter."""
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'prod_verification'))
from measure_t1 import reference,verify
from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone


class T1MeasurementTests(unittest.TestCase):
    def run_gauge(self,diameter,parameters=None):
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp);(stage/'build').mkdir()
            writer=STEPControl_Writer()
            self.assertEqual(writer.Transfer(reference('blind_hole',diameter),STEPControl_AsIs),IFSelect_RetDone)
            self.assertEqual(writer.Write(str(stage/'build/model.step')),IFSelect_RetDone)
            return verify(stage,'blind_hole',parameters=parameters)

    def test_final_geometry_passes(self):
        self.assertTrue(self.run_gauge(6)['comparison_passed'])

    def test_changed_holes_fail_original_expectation(self):
        self.assertFalse(self.run_gauge(7)['comparison_passed'])

    def test_explicit_diameter_experiment_passes(self):
        self.assertTrue(self.run_gauge(7,{'through_diameter':7})['comparison_passed'])


if __name__=='__main__':unittest.main()
