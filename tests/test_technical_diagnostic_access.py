import ast
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "liturgie_app.py").read_text(encoding="utf-8")
LABELS = ["🏠 Accueil", "ℹ️ Guide", "✨ Générer", "👥 Membres", "📋 Présences", "🕘 Historique"]

class DiagnosticAccessTests(unittest.TestCase):
    def test_role_isolation_and_container_mapping(self):
        tree = ast.parse(SOURCE)
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "_tabs_with_private_liturgical_drafts")
        for role in ("principal", "adjoint", "consultation", "", None):
            with self.subTest(role=role):
                st = MagicMock()
                st.session_state = {"auth_role": role, "liturgie_state": {}}
                created = []
                def tabs(labels, *args, **kwargs):
                    created.extend(labels)
                    return [MagicMock() for _ in labels]
                ns = {"st": st, "_original_tabs": tabs,
                      "APP_VERSION_OVERRIDE": "test",
                      "render_liturgical_drafts_tab": MagicMock()}
                exec(compile(ast.Module(body=[node], type_ignores=[]), "<access>", "exec"), ns)
                result = ns[node.name](LABELS)
                self.assertEqual(len(result), 6)
                self.assertEqual("🔧 Diagnostic technique" in created, role == "principal")
                self.assertEqual(st.dataframe.called, role == "principal")
                self.assertEqual(ns["render_liturgical_drafts_tab"].called, role == "principal")
                if role != "principal":
                    self.assertEqual(created, LABELS)

    def test_dynamic_core_compiles(self):
        tree = ast.parse(SOURCE)
        names = {"_replace_once", "_runtime_core_source"}
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
        ns = {"CORE_PATH": ROOT / "liturgie_app_core.py", "APP_VERSION_OVERRIDE": "test"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<core>", "exec"), ns)
        compile(ns["_runtime_core_source"](), "liturgie_app_core.py", "exec")

if __name__ == "__main__":
    unittest.main()
