"""Integration tests for zou platform and runtime MSBuild imports.

Run with: python -m unittest discover -s tests -p test_platform_runtime.py
"""

import pathlib
import subprocess
import sys
import tempfile
import unittest
from xml.sax.saxutils import quoteattr


ROOT = pathlib.Path(__file__).resolve().parents[1]


def run_project(xml, target="Inspect", **properties):
    with tempfile.TemporaryDirectory(prefix="zou-runtime-test-") as temp:
        project = pathlib.Path(temp) / "test.proj"
        project.write_text(xml, encoding="utf-8")
        command = ["dotnet", "msbuild", str(project), "-nologo", "-v:minimal", f"-t:{target}"]
        command.extend(f"-p:{key}={value}" for key, value in properties.items())
        return subprocess.run(command, text=True, capture_output=True, check=False)


def imported(name):
    return f"<Import Project={quoteattr(str(ROOT / name))} />"


BOOT_PROJECT = f"""<Project>
{imported('Boot.Runtime.props')}
<Target Name="Inspect"><Message Importance="high" Text="RESULT:$(Platform)|$(RuntimePlatform)|$(RuntimeIdentifier)|$(BuildWin)|$(BuildOsx)|$(BuildLinux)" /></Target>
</Project>"""


class PlatformRuntimeTests(unittest.TestCase):
    def run_boot(self, **properties):
        return run_project(BOOT_PROJECT, **properties)

    def assert_success(self, result):
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def assert_error(self, result, code, text):
        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn(f"error {code}:", result.stdout + result.stderr)
        self.assertIn(text, result.stdout + result.stderr)

    def test_platform_and_runtime_mappings(self):
        for platform, runtime in [("x86", "x86"), ("Win32", "x86"), ("x64", "x64"), ("arm64", "arm64")]:
            with self.subTest(platform=platform):
                result = self.run_boot(Platform=platform, RuntimeIdentifier=f"win-{runtime}")
                self.assert_success(result)
                self.assertIn(f"RESULT:{platform}|{runtime}|win-{runtime}|", result.stdout)

    def test_platform_from_rid_and_anycpu(self):
        result = self.run_boot(RuntimeIdentifier="win-ARM64")
        self.assert_success(result)
        self.assertIn("RESULT:arm64|arm64|win-ARM64|", result.stdout)
        for platform in ("AnyCPU", "Any CPU"):
            for rid, architecture in (("win-x86", "x86"), ("linux-x64", "x64"), ("win-ARM64", "arm64")):
                with self.subTest(platform=platform, rid=rid):
                    result = self.run_boot(Platform=platform, RuntimeIdentifier=rid)
                    self.assert_success(result)
                    self.assertIn(f"RESULT:{platform}|{architecture}|{rid}|", result.stdout)
            for rid in ("", "browser-wasm"):
                with self.subTest(platform=platform, rid=rid):
                    result = self.run_boot(Platform=platform, RuntimeIdentifier=rid)
                    self.assert_success(result)
                    self.assertIn(f"RESULT:{platform}||{rid}|", result.stdout)

    def test_anycpu_runtime_platform_and_rid_consistency(self):
        for platform in ("AnyCPU", "Any CPU"):
            with self.subTest(platform=platform):
                result = self.run_boot(Platform=platform, RuntimePlatform="ARM64", RuntimeIdentifier="win-arm64")
                self.assert_success(result)
                self.assertIn(f"RESULT:{platform}|ARM64|win-arm64|", result.stdout)
                result = self.run_boot(Platform=platform, RuntimePlatform="x64", RuntimeIdentifier="win-arm64")
                self.assert_error(result, "ZOU1009", "RuntimePlatform 'x64' is incompatible with RuntimeIdentifier 'win-arm64'")
                result = self.run_boot(Platform=platform, RuntimePlatform="x64", RuntimeIdentifier="browser-wasm")
                self.assert_success(result)
                self.assertIn(f"RESULT:{platform}|x64|browser-wasm|", result.stdout)
        result = self.run_boot(Platform="AnyCPU", RuntimePlatform="x64", RuntimeIdentifier="win-arm64", TargetFramework="netstandard2.0")
        self.assert_error(result, "ZOU1009", "RuntimePlatform 'x64' is incompatible with RuntimeIdentifier 'win-arm64'")

    def test_host_rid_and_netstandard_behavior(self):
        prefix = {"win32": "win", "darwin": "osx", "linux": "linux"}[sys.platform]
        result = self.run_boot(Platform="arm64")
        self.assert_success(result)
        self.assertIn(f"RESULT:arm64|arm64|{prefix}-arm64|", result.stdout)
        result = self.run_boot(Platform="arm64", RuntimeIdentifier="win-arm64", TargetFramework="netstandard2.0")
        self.assert_success(result)
        self.assertIn("RESULT:arm64|arm64||", result.stdout)

    def test_rejects_mismatched_known_rids_but_not_unknown_rids(self):
        for platform, rid in [("x64", "win-arm64"), ("arm64", "linux-x64"), ("Win32", "win-x64"), ("x86", "win-ARM64")]:
            with self.subTest(platform=platform, rid=rid):
                self.assert_error(self.run_boot(Platform=platform, RuntimeIdentifier=rid), "ZOU1006", f"Platform '{platform}' is incompatible with RuntimeIdentifier '{rid}'")
        self.assert_success(self.run_boot(Platform="x64", RuntimeIdentifier="browser-wasm"))
        self.assert_error(self.run_boot(Platform="arm64", RuntimeIdentifier="win-x64", TargetFramework="netstandard2.0"), "ZOU1006", "Platform 'arm64' is incompatible with RuntimeIdentifier 'win-x64'")

    def test_rejects_unknown_platform(self):
        self.assert_error(self.run_boot(Platform="arm65"), "ZOU1005", "Unsupported platform 'arm65'")

    def test_rejects_non_windows_rid_for_windows_target_framework(self):
        for rid in ("linux-x64", "osx-arm64"):
            with self.subTest(rid=rid):
                result = self.run_boot(TargetFramework="net8.0-windows10.0.19041.0", RuntimeIdentifier=rid)
                self.assert_error(result, "ZOU1010", f"TargetFramework 'net8.0-windows10.0.19041.0' is incompatible with non-Windows RuntimeIdentifier '{rid}'")

        self.assert_success(self.run_boot(TargetFramework="net8.0-windows", RuntimeIdentifier="win-x64"))
        self.assert_success(self.run_boot(TargetFramework="net8.0", RuntimeIdentifier="linux-x64"))
        self.assert_error(self.run_boot(TargetFramework="net8.0-windows", RuntimeIdentifier="osx-x64", CrossBuild="true"), "ZOU1010", "incompatible with non-Windows RuntimeIdentifier")

    def test_rejects_runtime_platform_changed_after_import(self):
        project = BOOT_PROJECT.replace('<Target Name="Inspect">', '<PropertyGroup><RuntimePlatform>x86</RuntimePlatform></PropertyGroup><Target Name="Inspect">')
        self.assert_error(run_project(project, Platform="arm64"), "ZOU1007", "Platform 'arm64' is incompatible with RuntimePlatform 'x86'")

    def test_error_catalog_import_order_and_direct_cross_build_import(self):
        project = BOOT_PROJECT.replace(imported('Boot.Runtime.props'), imported('zou.errors.props') + imported('Boot.Runtime.props'))
        result = run_project(project, Platform="arm65")
        self.assert_error(result, "ZOU1005", "Unsupported platform 'arm65'")
        self.assertNotIn("MSB4011", result.stdout + result.stderr)
        project = BOOT_PROJECT.replace(imported('Boot.Runtime.props'), imported('Boot.Runtime.props') + imported('zou.props'))
        result = run_project(project, Platform="arm65")
        self.assert_error(result, "ZOU1005", "Unsupported platform 'arm65'")
        self.assertNotIn("MSB4011", result.stdout + result.stderr)
        project = f'<Project>{imported("Boot.CrossBuild.props")}<Target Name="Inspect" /></Project>'
        self.assert_error(run_project(project, ZouAgentType="CSharp", CrossBuild="true", Platform="AnyCPU"), "ZOU1008", "CrossBuild requires an architecture")

    def test_cross_build_defaults_to_x64_only_when_architecture_unspecified(self):
        project = BOOT_PROJECT.replace('</Target>', '<Message Importance="high" Text="RUNTIME:%(RuntimeOs.Identity)|%(RuntimeOs.RuntimeIdentifier)|%(RuntimeOs.RuntimeFolder)" /></Target>')
        result = run_project(project, ZouAgentType="CSharp", CrossBuild="true")
        self.assert_success(result)
        self.assertIn("RESULT:x64|x64||true|true|true", result.stdout)
        for os in ("win", "osx", "linux"):
            self.assertIn(f"RUNTIME:{os}|{os}-x64|{os}-x64", result.stdout)

        result = self.run_boot(ZouAgentType="CSharp", CrossBuild="true", RuntimePlatform="arm64")
        self.assert_success(result)
        self.assertIn("RESULT:|arm64||true|true|true", result.stdout)
        result = self.run_boot(ZouAgentType="CSharp", CrossBuild="true", RuntimeIdentifier="win-arm64")
        self.assert_success(result)
        self.assertIn("RESULT:arm64|arm64|win-arm64|true|true|true", result.stdout)
        self.assert_error(self.run_boot(ZouAgentType="CSharp", CrossBuild="true", RuntimeIdentifier="browser-wasm"), "ZOU1008", "CrossBuild requires an architecture")

        for properties in ({"ZouAgentType": "CSharp", "CrossBuild": "false"},
                           {"ZouAgentType": "CSharp", "CrossBuild": "true", "SkipCrossBuild": "true"},
                           {"ZouAgentType": "CSharp", "CrossBuild": "true", "BuildingInsideVisualStudio": "true"},
                           {"CrossBuild": "true"}):
            with self.subTest(properties=properties):
                result = self.run_boot(**properties)
                self.assert_success(result)
                self.assertIn("RESULT:|||", result.stdout)

    def test_cross_build_requires_architecture_only_when_effective(self):
        self.assert_error(self.run_boot(ZouAgentType="CSharp", CrossBuild="true", Platform="AnyCPU"), "ZOU1008", "CrossBuild requires an architecture")
        self.assert_success(self.run_boot(ZouAgentType="CSharp", CrossBuild="true", SkipCrossBuild="true", Platform="AnyCPU"))
        self.assert_success(self.run_boot(ZouAgentType="CSharp", CrossBuild="true", BuildingInsideVisualStudio="true", Platform="AnyCPU"))
        self.assert_success(self.run_boot(CrossBuild="true", Platform="AnyCPU"))
        result = self.run_boot(ZouAgentType="CSharp", CrossBuild="true", Platform="arm64")
        self.assert_success(result)
        self.assertIn("|true|true|true", result.stdout)
        result = self.run_boot(ZouAgentType="CSharp", CrossBuild="true", Platform="x86")
        self.assert_success(result)
        self.assertIn("|true|false|false", result.stdout)
        result = self.run_boot(ZouAgentType="CSharp", CrossBuild="true", RuntimeIdentifier="linux-x64")
        self.assert_success(result)
        self.assertIn("RESULT:x64|x64|linux-x64|true|true|true", result.stdout)
        for platform in ("AnyCPU", "Any CPU"):
            for rid, architecture, expected in (("linux-x64", "x64", "true|true|true"), ("win-arm64", "arm64", "true|true|true"), ("win-x86", "x86", "true|false|false")):
                with self.subTest(platform=platform, rid=rid):
                    result = self.run_boot(ZouAgentType="CSharp", CrossBuild="true", Platform=platform, RuntimeIdentifier=rid)
                    self.assert_success(result)
                    self.assertIn(f"RESULT:{platform}|{architecture}|{rid}|{expected}", result.stdout)
            self.assert_error(self.run_boot(ZouAgentType="CSharp", CrossBuild="true", Platform=platform, RuntimeIdentifier="browser-wasm"), "ZOU1008", "CrossBuild requires an architecture")

    def test_anycpu_cross_build_generates_os_runtime_items(self):
        project = BOOT_PROJECT.replace('</Target>', '<Message Importance="high" Text="RUNTIME:%(RuntimeOs.Identity)|%(RuntimeOs.RuntimeIdentifier)|%(RuntimeOs.RuntimeFolder)" /></Target>')
        result = run_project(project, ZouAgentType="CSharp", CrossBuild="true", Platform="AnyCPU", RuntimeIdentifier="linux-x64")
        self.assert_success(result)
        for os in ("win", "osx", "linux"):
            self.assertIn(f"RUNTIME:{os}|{os}-x64|{os}-x64", result.stdout)

    def test_arm64_default_and_override_are_used_for_redistribution(self):
        project = f'''<Project>
<PropertyGroup><CoreTargetFramework>net8.0</CoreTargetFramework><FullTargetFramework>net48</FullTargetFramework><RuntimePlatform>arm64</RuntimePlatform><BareTargetFramework>net8.0</BareTargetFramework></PropertyGroup>
<ItemGroup><ImportProject Include="example.csproj" /></ItemGroup>
{imported('ImportProject.targets')}
{imported('Redist.ImportProject.targets')}
<Target Name="ImportProjectCrossBuild" DependsOnTargets="ImportProjectInit" />
<Target Name="Inspect" DependsOnTargets="RedistImportProjectInit"><Message Importance="high" Text="RESULT:%(ImportProject.RedistArm64Framework)|%(ImportProject.BareTargetFramework)|%(ImportProject.RuntimeIdentifiers)" /></Target>
</Project>'''
        result = run_project(project)
        self.assert_success(result)
        self.assertIn("RESULT:net8.0|net8.0|win-arm64", result.stdout)
        custom_project = project.replace('<ImportProject Include="example.csproj" />', '<ImportProject Include="example.csproj"><RedistArm64Framework>net9.0</RedistArm64Framework></ImportProject>')
        result = run_project(custom_project)
        self.assert_success(result)
        self.assertIn("RESULT:net9.0|net9.0|win-arm64", result.stdout)

    def test_cross_build_skips_non_windows_variants_for_resolved_windows_framework(self):
        with tempfile.TemporaryDirectory(prefix="zou-tfm-test-") as temp:
            temp = pathlib.Path(temp)
            windows = temp / "windows.csproj"
            windows_build = temp / "windows-build.csproj"
            portable = temp / "portable.csproj"
            for path, tfm in ((windows, "net8.0-windows10.0.19041.0"), (windows_build, "net8.0-windows"), (portable, "net8.0")):
                path.write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>{tfm}</TargetFramework></PropertyGroup>{imported("Boot.Platform.props")}</Project>', encoding="utf-8")
            project = f'''<Project>
<PropertyGroup><CoreTargetFramework>net8.0</CoreTargetFramework><FullTargetFramework>net48</FullTargetFramework><RuntimePlatform>$(TestArchitecture)</RuntimePlatform><CrossBuild>$(TestCrossBuild)</CrossBuild><SkipCrossBuild>$(TestSkipCrossBuild)</SkipCrossBuild></PropertyGroup>
<ItemGroup>
  <ImportProject Include={quoteattr(str(windows))}><RuntimeOs>win</RuntimeOs><RuntimeIdentifier>win-$(TestArchitecture)</RuntimeIdentifier></ImportProject>
  <ImportProject Include={quoteattr(str(windows))}><RuntimeOs>osx</RuntimeOs><RuntimeIdentifier>osx-$(TestArchitecture)</RuntimeIdentifier></ImportProject>
  <ImportProject Include={quoteattr(str(windows))}><RuntimeOs>linux</RuntimeOs><RuntimeIdentifier>linux-$(TestArchitecture)</RuntimeIdentifier></ImportProject>
  <ImportProject Include={quoteattr(str(windows_build))}><RuntimeOs>linux</RuntimeOs><Targets>Build</Targets></ImportProject>
  <ImportProject Include={quoteattr(str(portable))}><RuntimeOs>linux</RuntimeOs><RuntimeIdentifier>linux-$(TestArchitecture)</RuntimeIdentifier></ImportProject>
  <ImportProject Include="other.vcxproj"><RuntimeOs>linux</RuntimeOs></ImportProject>
</ItemGroup>
<UsingTask TaskName="AddBuildOptions" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)\\Microsoft.Build.Tasks.Core.dll">
<ParameterGroup><Projects ParameterType="Microsoft.Build.Framework.ITaskItem[]" /><ProjectsOutput ParameterType="Microsoft.Build.Framework.ITaskItem[]" Output="true" /></ParameterGroup>
<Task><Code Type="Fragment" Language="cs"><![CDATA[
ProjectsOutput = Projects.Select(p => {{ var item = new Microsoft.Build.Utilities.TaskItem(p); item.SetMetadata("Properties", "BareTargetFramework=" + p.GetMetadata("BareTargetFramework") + ";RuntimeIdentifier=" + p.GetMetadata("RuntimeIdentifier")); return (Microsoft.Build.Framework.ITaskItem)item; }}).ToArray();
]]></Code></Task></UsingTask>
{imported('ImportProject.targets')}
{imported('Redist.ImportProject.targets')}
<Target Name="ImportProjectCrossBuild" DependsOnTargets="ImportProjectInit" />
<Target Name="Inspect" DependsOnTargets="RedistImportProjectInit"><Message Importance="high" Text="RESULT:%(ImportProject.Filename)|%(ImportProject.RuntimeOs)|%(ImportProject.RuntimeIdentifier)|%(ImportProject.BareTargetFramework)" /></Target>
</Project>'''
            for architecture in ("x64", "arm64"):
                with self.subTest(architecture=architecture):
                    result = run_project(project, TestArchitecture=architecture, TestCrossBuild="true")
                    self.assert_success(result)
                    self.assertIn(f"RESULT:windows|win|win-{architecture}|net8.0", result.stdout)
                    self.assertNotIn("RESULT:windows|osx|", result.stdout)
                    self.assertNotIn("RESULT:windows|linux|", result.stdout)
                    self.assertIn("RESULT:windows-build|linux||net8.0", result.stdout)
                    self.assertIn(f"RESULT:portable|linux|linux-{architecture}|net8.0", result.stdout)
                    self.assertIn("RESULT:other|linux|", result.stdout)
                    self.assertIn("for osx: resolved target framework is Windows-only", result.stdout)
                    self.assertIn("for linux: resolved target framework is Windows-only", result.stdout)

            for cross, skip in (("false", "false"), ("true", "true")):
                with self.subTest(cross=cross, skip=skip):
                    result = run_project(project, TestArchitecture="x64", TestCrossBuild=cross, TestSkipCrossBuild=skip)
                    self.assert_success(result)
                    self.assertIn("RESULT:windows|osx|osx-x64|net8.0", result.stdout)
                    self.assertIn("RESULT:windows|linux|linux-x64|net8.0", result.stdout)

    def test_import_project_does_not_forward_parent_agent_type(self):
        project = f'''<Project>
<PropertyGroup><ZouAgentType>CSharp</ZouAgentType></PropertyGroup>
{imported('ImportProject.targets')}
<ItemGroup><ImportProject Include="child.msbuildproj" /><ImportProject Include="child.csproj" /></ItemGroup>
<Target Name="Inspect"><Message Importance="high" Text="RESULT:%(ImportProject.Identity)|%(ImportProject.ZouAgentType)|END" /></Target>
</Project>'''
        result = run_project(project)
        self.assert_success(result)
        self.assertIn("RESULT:child.msbuildproj||END", result.stdout)
        self.assertIn("RESULT:child.csproj||END", result.stdout)

    def test_windows_framework_preserves_imported_rid_except_for_build(self):
        project = f'''<Project>
<PropertyGroup><CoreTargetFramework>net8.0-windows</CoreTargetFramework><FullTargetFramework>net8.0-windows</FullTargetFramework><WindowsTargetFramework>net8.0-windows</WindowsTargetFramework></PropertyGroup>
<ItemGroup><ImportProject Include="example.csproj"><RuntimeIdentifier>$(TestRid)</RuntimeIdentifier><Targets>$(TestTargets)</Targets></ImportProject></ItemGroup>
<UsingTask TaskName="MulJoin" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)\\Microsoft.Build.Tasks.Core.dll">
<ParameterGroup><Input ParameterType="Microsoft.Build.Framework.ITaskItem[]" /><Items ParameterType="Microsoft.Build.Framework.ITaskItem[]" /><ItemName ParameterType="System.String" /><Output ParameterType="Microsoft.Build.Framework.ITaskItem[]" Output="true" /></ParameterGroup>
<Task><Code Type="Fragment" Language="cs"><![CDATA[ Output = Input; ]]></Code></Task>
</UsingTask>
{imported('ImportProject.targets')}
<Target Name="Inspect" DependsOnTargets="ImportProjectCrossBuild"><Message Importance="high" Text="RESULT:%(ImportProject.RuntimeIdentifier)|%(ImportProject.Targets)|END" /></Target>
</Project>'''
        for architecture in ("x86", "x64", "arm64"):
            for target in ("", "Publish", "Build"):
                with self.subTest(architecture=architecture, target=target):
                    rid = f"win-{architecture}"
                    result = run_project(project, RuntimePlatform=architecture, TestRid=rid, TestTargets=target)
                    self.assert_success(result)
                    expected_rid = "" if target == "Build" else rid
                    self.assertIn(f"RESULT:{expected_rid}|{target}|END", result.stdout)


if __name__ == "__main__":
    unittest.main()
