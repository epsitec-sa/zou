"""Integration tests for the ImportProject external MSBuild process.

Run with: python -m unittest discover -s tests -p test_import_project_encoding.py
"""

import pathlib
import subprocess
import tempfile
import unittest
from xml.sax.saxutils import quoteattr


ROOT = pathlib.Path(__file__).resolve().parents[1]


class ImportProjectEncodingTests(unittest.TestCase):
    def run_import(self, fail=False, unicode_path=False):
        with tempfile.TemporaryDirectory(prefix="zou-import-test-") as temp:
            directory = pathlib.Path(temp) / ("Crésus 日本" if unicode_path else "ascii path")
            directory.mkdir()
            child = directory / "child.proj"
            child.write_text(
                """<Project DefaultTargets="Build">
  <Target Name="Build">
    <Message Importance="high" Text="CHILD: Crésus &#x2022; &#x1F680;" />
    <Error Condition="'$(FailChild)' == 'true'" Text="CHILD-FAILURE" />
  </Target>
</Project>""",
                encoding="utf-8",
            )
            parent = directory / "parent.proj"
            parent.write_text(
                f"""<Project>
  <PropertyGroup><SignTargetsImported>true</SignTargetsImported><BuildAny>true</BuildAny></PropertyGroup>
  <ItemGroup><ImportProject Include={quoteattr(str(child))} /></ItemGroup>
  <Import Project={quoteattr(str(ROOT / 'ImportProject.targets'))} />
  <Target Name="UpdateMSBuildProjects">
    <ItemGroup>
      <MSBuildProject Include={quoteattr(str(child))}>
        <Prefix>test</Prefix>
        <UseMSBuildTask>false</UseMSBuildTask>
        <Properties>FailChild={'true' if fail else 'false'}</Properties>
        <Command>dotnet build</Command>
        <Options>-nologo -nr:false -p:FailChild={'true' if fail else 'false'}</Options>
      </MSBuildProject>
    </ItemGroup>
  </Target>
</Project>""",
                encoding="utf-8",
            )
            return subprocess.run(
                ["dotnet", "msbuild", str(parent), "-nologo", "-nr:false", "-v:minimal", "-t:ImportProject"],
                encoding="utf-8",
                capture_output=True,
                check=False,
            )

    def test_child_msbuild_unicode_output_and_project_path(self):
        for unicode_path in (False, True):
            with self.subTest(unicode_path=unicode_path):
                result = self.run_import(unicode_path=unicode_path)
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn("CHILD: Crésus • 🚀", result.stdout)

    def test_child_failure_is_reported(self):
        result = self.run_import(fail=True)
        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("CHILD: Crésus • 🚀", result.stdout)
        self.assertIn("CHILD-FAILURE", result.stdout + result.stderr)
        self.assertIn("MSB3073", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
