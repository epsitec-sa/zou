"""Exercise platform propagation through small real zou agent graphs."""

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.sax.saxutils import quoteattr


ROOT = pathlib.Path(__file__).resolve().parents[1]
HOST_OS = {'win32': 'win', 'darwin': 'osx', 'linux': 'linux'}[sys.platform]


def imported(name):
    return f'<Import Project={quoteattr(str(ROOT / name))} />'


def agent(children='', forward='Generic.Forward.props', before=''):
    return f'''<Project DefaultTargets="Build">
{before}
{imported(forward)}
<Target Name="Capture" BeforeTargets="Build">
  <Message Importance="high" Text="NODE:$(MSBuildProjectName)|$(Platform)|$(RuntimePlatform)|$(RuntimeIdentifier)|$(RuntimeFolder)|$(BuildWin)|$(BuildOsx)|$(BuildLinux)" />
</Target>
<ItemGroup>{children}</ItemGroup>
{imported('Import.targets')}
</Project>'''


class AgentPlatformGraphTests(unittest.TestCase):
    def run_graph(self, root, child=None, grandchild=None, target=None, child_name='child.msbuildproj', expect_success=True, engine='dotnet', **properties):
        with tempfile.TemporaryDirectory(prefix='zou-graph-test-') as directory:
            directory = pathlib.Path(directory)
            (directory / 'root.msbuildproj').write_text(root, encoding='utf-8')
            if child is not None:
                (directory / child_name).write_text(child, encoding='utf-8')
            if grandchild is not None:
                (directory / 'grandchild.msbuildproj').write_text(grandchild, encoding='utf-8')
            command = ['dotnet', 'msbuild'] if engine == 'dotnet' else [engine]
            command.extend([str(directory / 'root.msbuildproj'), '-nologo', '-v:minimal'])
            if target:
                command.append(f'-t:{target}')
            command.extend(f'-p:{key}={value}' for key, value in properties.items())
            result = subprocess.run(command, text=True, capture_output=True, check=False)
            if expect_success:
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            else:
                self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
            return result.stdout + result.stderr

    def test_default_is_available_before_runtime_is_computed(self):
        output = self.run_graph(agent())
        self.assertIn(f'NODE:root|x64|x64||{HOST_OS}-x64|', output)

    def test_generic_agents_and_legacy_aliases(self):
        with tempfile.TemporaryDirectory(prefix='zou-generic-agent-') as directory:
            project = pathlib.Path(directory) / 'root.msbuildproj'
            for names, is_forward in ((('Generic.Agent.props', 'Agent.props'), False),
                                      (('Generic.Forward.props', 'Forward.props'), True)):
                results = []
                for name in names:
                    with self.subTest(sheet=name):
                        project.write_text(agent(forward=name), encoding='utf-8')
                        command = ['dotnet', 'msbuild', str(project), '-nologo',
                                   '-getProperty:ZouAgentType,_ZouForwardAgent,SkipCrossBuild,CrossBuild,BuildWin,BuildOsx,BuildLinux',
                                   '-p:RuntimeIdentifier=win-x64', '-p:CrossBuild=true']
                        result = subprocess.run(command, text=True, capture_output=True, check=False)
                        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                        values = json.loads(result.stdout)['Properties']
                        self.assertEqual('Generic', values['ZouAgentType'])
                        self.assertEqual('true', values['CrossBuild'])
                        self.assertEqual('true' if is_forward else '', values['_ZouForwardAgent'])
                        self.assertEqual('true' if is_forward else '', values['SkipCrossBuild'])
                        self.assertEqual('true', values['BuildWin'])
                        self.assertEqual('false' if is_forward else 'true', values['BuildOsx'])
                        self.assertEqual('false' if is_forward else 'true', values['BuildLinux'])
                        results.append(values)
                self.assertEqual(*results)

    def test_default_can_be_selected_before_import(self):
        root = agent(before='<PropertyGroup><ZouDefaultPlatform>arm64</ZouDefaultPlatform></PropertyGroup>')
        output = self.run_graph(root)
        self.assertIn(f'NODE:root|arm64|arm64||{HOST_OS}-arm64|', output)

    @unittest.skipUnless(shutil.which('zou'), 'zou CLI not installed')
    def test_zou_build_without_platform_options(self):
        with tempfile.TemporaryDirectory(prefix='zou-cli-graph-test-') as directory:
            project = pathlib.Path(directory) / 'root.msbuildproj'
            project.write_text(agent(), encoding='utf-8')
            result = subprocess.run(['zou', 'build', str(project)], text=True, capture_output=True, check=False)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertIn(f'NODE:root|x64|x64||{HOST_OS}-x64|', result.stdout)

    def test_agent_log_prefix_shows_platform_without_parent_framework(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><Platform>x86</Platform></ImportProject>
<ImportProject Include="child.msbuildproj"><Platform>x64</Platform></ImportProject>''',
                     forward='Cs.Forward.props', before='<PropertyGroup><BareTargetFramework>net8.0</BareTargetFramework></PropertyGroup>')
        output = self.run_graph(root, agent(), Configuration='Release', RuntimeIdentifier='win-arm64')
        for architecture in ('x86', 'x64'):
            self.assertIn(f'[Release|win-{architecture}]', output)
            self.assertIn(f'NODE:child|{architecture}|{architecture}|win-{architecture}|win-{architecture}|', output)
        self.assertLess(output.index('[Release|win-x86]'), output.index('NODE:child|x86|'))
        self.assertLess(output.index('NODE:child|x86|'), output.index('[Release|win-x64]'))
        self.assertLess(output.index('[Release|win-x64]'), output.index('NODE:child|x64|'))
        self.assertNotIn('|net8.0]', output)

    def test_root_agent_uses_the_same_log_prefix_as_children(self):
        root = agent('<ImportProject Include="child.msbuildproj" />')
        child = agent(forward='Cs.Agent.props')
        output = self.run_graph(root, child, Configuration='Release', RuntimeIdentifier='win-x64',
                                ZouShowAgentType='true')
        root_line = '[Release|win-x64|Generic.Forward]'
        child_line = '[Release|win-x64|CSharp.Agent]'
        self.assertEqual(2, output.count(root_line), output)
        self.assertEqual(2, output.count(child_line), output)
        self.assertLess(output.index(root_line), output.index(child_line))
        self.assertGreater(output.rindex(root_line), output.rindex(child_line))
        self.assertIn('root.msbuildproj', output)
        self.assertIn('child.msbuildproj', output)

    def test_agent_type_option_uses_child_type_per_platform(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><Platform>x86</Platform></ImportProject>
<ImportProject Include="child.msbuildproj"><Platform>x64</Platform></ImportProject>''', forward='Cs.Forward.props')
        child = f'''<Project DefaultTargets="Build">
<Import Project={quoteattr(str(ROOT / 'Generic.Forward.props'))} Condition="'$(Platform)' == 'x86'" />
<Import Project={quoteattr(str(ROOT / 'Cs.Forward.props'))} Condition="'$(Platform)' == 'x64'" />
{imported('Import.targets')}
</Project>'''
        output = self.run_graph(root, child, Configuration='Release', RuntimeIdentifier='win-arm64', ZouShowAgentType='true')
        self.assertIn('[Release|win-x86|Generic.Forward]', output)
        self.assertIn('[Release|win-x64|CSharp.Forward]', output)
        output = self.run_graph(root, child, target='Clean', Configuration='Release', ZouShowAgentType='true')
        self.assertIn('[Release|agent|Generic.Forward]', output)
        self.assertIn('[Release|agent|CSharp.Forward]', output)

    def test_agent_type_option_propagates_through_nested_graph(self):
        root = agent('<ImportProject Include="child.msbuildproj" />')
        child = agent('<ImportProject Include="grandchild.msbuildproj" />', forward='Cs.Forward.props')
        output = self.run_graph(root, child, agent(forward='Cs.Agent.props'), Configuration='Release',
                                RuntimeIdentifier='win-x64', ZouShowAgentType='true')
        self.assertIn('[Release|win-x64|CSharp.Forward]', output)
        self.assertIn('[Release|win-x64|CSharp.Agent]', output)
        output = self.run_graph(root, agent(forward='Generic.Agent.props'), Configuration='Release',
                                RuntimeIdentifier='win-x64', ZouShowAgentType='true')
        self.assertIn('[Release|win-x64|Generic.Agent]', output)

    def test_agent_type_option_identifies_specialized_forwarders(self):
        root = agent('<ImportProject Include="child.msbuildproj" />')
        for sheet, kind in (('Cpp.Forward.props', 'Cpp.Forward'), ('Go.Forward.props', 'Go.Forward'),
                            ('Goblin.Forward.props', 'Goblin.Forward')):
            with self.subTest(sheet=sheet):
                child = agent(forward=sheet, before='<PropertyGroup><Version>1.0</Version></PropertyGroup>')
                output = self.run_graph(root, child, Configuration='Release', RuntimeIdentifier='win-x64',
                                        ZouShowAgentType='true')
                self.assertIn(f'[Release|win-x64|{kind}]', output)

    def test_agent_type_option_does_not_query_leaf_projects(self):
        root = agent('<ImportProject Include="child.csproj"><Targets>Build</Targets></ImportProject>', forward='Cs.Forward.props')
        child = '<Project><Target Name="Restore" /><Target Name="Build" /></Project>'
        output = self.run_graph(root, child, child_name='child.csproj', Configuration='Release',
                                RuntimeIdentifier='win-x64', ZouShowAgentType='true')
        self.assertIn('[Release|win-x64|CSharp.Forward]', output)
        self.assertIn('child.csproj', output)
        self.assertNotIn('child.csproj', next(line for line in output.splitlines() if '|CSharp.Forward]' in line))

    def test_go_parent_does_not_add_go_suffix_to_agent(self):
        root = agent('<ImportProject Include="child.msbuildproj" />', forward='Go.Forward.props',
                     before='<PropertyGroup><Version>1.0</Version></PropertyGroup>')
        output = self.run_graph(root, agent(), Configuration='Release', RuntimeIdentifier='win-x64')
        lines = [line for line in output.splitlines() if 'child.msbuildproj' in line and '[Release|' in line]
        self.assertTrue(lines, output)
        self.assertTrue(all('[Release|win-x64]' in line for line in lines), output)

    def test_explicit_agent_prefix_is_preserved(self):
        root = agent('<ImportProject Include="child.msbuildproj"><Prefix>custom</Prefix></ImportProject>',
                     forward='Cs.Forward.props', before='<PropertyGroup><BareTargetFramework>net8.0</BareTargetFramework></PropertyGroup>')
        output = self.run_graph(root, agent(), Configuration='Release', RuntimeIdentifier='win-x64')
        self.assertIn('[custom]', output)
        self.assertNotIn('[custom|', output)

    def test_leaf_log_prefix_retains_platform_and_framework(self):
        root = agent('<ImportProject Include="child.csproj"><Targets>Build</Targets></ImportProject>',
                     forward='Cs.Forward.props', before='<PropertyGroup><BareTargetFramework>net8.0</BareTargetFramework></PropertyGroup>')
        child = '<Project><Target Name="Restore" /><Target Name="Build" /></Project>'
        output = self.run_graph(root, child, child_name='child.csproj', Configuration='Release', RuntimeIdentifier='win-x64')
        self.assertIn('[Release|win-x64|net8.0]', output)

    def test_child_metadata_overrides_options_across_nested_agents(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><Platform>x86</Platform></ImportProject>
<ImportProject Include="child.msbuildproj"><Platform>x64</Platform></ImportProject>''')
        child = agent('<ImportProject Include="grandchild.msbuildproj" />')
        output = self.run_graph(root, child, agent(), Platform='arm64', RuntimeIdentifier='win-arm64')
        for architecture in ('x86', 'x64'):
            self.assertIn(f'NODE:child|{architecture}|{architecture}|win-{architecture}|win-{architecture}|', output)
            self.assertIn(f'NODE:grandchild|{architecture}|{architecture}|win-{architecture}|win-{architecture}|', output)

    def test_explicit_child_rid_and_anycpu_runtime_win_over_parent(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><Platform>AnyCPU</Platform>
<RuntimePlatform>arm64</RuntimePlatform><RuntimeIdentifier>win-arm64</RuntimeIdentifier></ImportProject>''')
        output = self.run_graph(root, agent(), Platform='x64', RuntimeIdentifier='win-x64')
        self.assertIn('NODE:child|AnyCPU|arm64|win-arm64|win-arm64|', output)

    def test_default_does_not_replace_explicit_runtime(self):
        for sheet in ('Generic.Forward.props', 'Cs.Forward.props'):
            with self.subTest(sheet=sheet):
                output = self.run_graph(agent(forward=sheet), RuntimeIdentifier='win-arm64')
                self.assertIn('NODE:root|arm64|arm64|win-arm64|win-arm64|', output)

    def test_go_agent_uses_requested_runtime_architecture(self):
        with tempfile.TemporaryDirectory(prefix='zou-go-test-') as directory:
            project = pathlib.Path(directory) / 'root.msbuildproj'
            project.write_text(agent(forward='Go.Forward.props', before='<PropertyGroup><Version>1.0</Version></PropertyGroup>'), encoding='utf-8')
            for rid, platform, go_arch in (('win-arm64', 'arm64', 'arm64'), ('win-x86', 'x86', '386'), ('win-x64', 'x64', 'amd64')):
                with self.subTest(rid=rid):
                    result = subprocess.run(['dotnet', 'msbuild', str(project), '-nologo', '-getProperty:Platform,RuntimePlatform,GoArch', f'-p:RuntimeIdentifier={rid}'], text=True, capture_output=True, check=False)
                    self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                    values = json.loads(result.stdout)['Properties']
                    self.assertEqual({'Platform': platform, 'RuntimePlatform': platform, 'GoArch': go_arch}, values)

    def test_explicit_child_platform_overrides_parent_runtime_platform(self):
        root = agent('<ImportProject Include="child.msbuildproj"><Platform>x86</Platform></ImportProject>')
        output = self.run_graph(root, agent(), Platform='AnyCPU', RuntimePlatform='arm64', RuntimeIdentifier='win-arm64')
        self.assertIn('NODE:child|x86|x86|win-x86|win-x86|', output)

    @unittest.skipUnless(sys.platform == 'win32' and shutil.which('msbuild'), 'full MSBuild not available')
    def test_cpp_agent_default_is_set_before_cpp_imports(self):
        output = self.run_graph(agent(forward='Cpp.Agent.props'), engine=shutil.which('msbuild'))
        self.assertIn('NODE:root|x64|x64||win-x64|', output)
        output = self.run_graph(agent(forward='Cpp.Agent.props'), engine=shutil.which('msbuild'), RuntimeIdentifier='win-arm64')
        self.assertIn('NODE:root|arm64|arm64|win-arm64|win-arm64|', output)

    def test_cross_build_uses_each_child_architecture(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><Platform>x86</Platform></ImportProject>
<ImportProject Include="child.msbuildproj"><Platform>arm64</Platform></ImportProject>''', forward='Cs.Agent.props')
        output = self.run_graph(root, agent(), CrossBuild='true')
        self.assertEqual(1, output.count('NODE:child|x86|x86|win-x86|win-x86|'))
        for os in ('win', 'osx', 'linux'):
            self.assertEqual(1, output.count(f'NODE:child|arm64|arm64|{os}-arm64|{os}-arm64|'))

    def test_explicit_child_rid_is_not_multiplied_by_cross_build(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><RuntimeIdentifier>win-arm64</RuntimeIdentifier></ImportProject>''', forward='Cs.Agent.props')
        output = self.run_graph(root, agent(), CrossBuild='true')
        self.assertEqual(1, output.count('NODE:child|arm64|arm64|win-arm64|win-arm64|'))
        self.assertEqual(1, output.count('NODE:child|'))

    def test_win32_is_mapped_to_x86(self):
        root = agent('<ImportProject Include="child.msbuildproj"><Platform>Win32</Platform></ImportProject>')
        output = self.run_graph(root, agent(), Platform='x64', RuntimeIdentifier='win-x64')
        self.assertIn('NODE:child|Win32|x86|win-x86|win-x86|', output)

    def test_build_target_does_not_inherit_removed_global_rid(self):
        root = agent('''<ImportProject Include="child.msbuildproj"><Platform>x86</Platform><Targets>Build</Targets></ImportProject>''')
        output = self.run_graph(root, agent(), Platform='x64', RuntimeIdentifier='win-x64')
        self.assertIn('NODE:child|x86|x86||win-x86|', output)

    def test_conflicting_child_metadata_fails_before_build(self):
        cases = (
            ('<Platform>x86</Platform><RuntimePlatform>arm64</RuntimePlatform>', 'incompatible Platform'),
            ('<Platform>x86</Platform><RuntimeIdentifier>win-arm64</RuntimeIdentifier><Targets>Build</Targets>', 'incompatible RuntimePlatform'),
        )
        for metadata, error in cases:
            with self.subTest(metadata=metadata):
                root = agent(f'<ImportProject Include="child.msbuildproj">{metadata}</ImportProject>')
                output = self.run_graph(root, agent(), expect_success=False)
                self.assertIn(error, output)
                self.assertNotIn('NODE:child|', output)

    def test_leaf_process_receives_child_platform_not_parent_option(self):
        root = agent('<ImportProject Include="child.csproj"><Platform>x86</Platform></ImportProject>')
        child = '''<Project DefaultTargets="Build"><Target Name="Restore" /><Target Name="Build">
<Message Importance="high" Text="LEAF:$(Platform)|$(RuntimePlatform)|$(RuntimeIdentifier)" />
</Target></Project>'''
        output = self.run_graph(root, child, child_name='child.csproj', Platform='x64', RuntimeIdentifier='win-x64')
        self.assertIn('LEAF:x86|x86|win-x86', output)

    def test_redist_framework_uses_child_architecture(self):
        items = '''<ImportProject Include="one.csproj"><Platform>x86</Platform><RedistX86Framework>net8.0</RedistX86Framework></ImportProject>
<ImportProject Include="two.csproj"><Platform>arm64</Platform><RedistArm64Framework>net10.0</RedistArm64Framework></ImportProject>'''
        root = agent(items).replace('</Project>', f'''{imported('Redist.ImportProject.targets')}
<Target Name="Inspect" DependsOnTargets="RedistImportProjectInit">
<Message Importance="high" Text="REDIST:%(ImportProject.Filename)|%(ImportProject.RuntimePlatform)|%(ImportProject.BareTargetFramework)" />
</Target></Project>''')
        output = self.run_graph(root, target='Inspect', Platform='x64', RuntimeIdentifier='win-x64')
        self.assertIn('REDIST:one|x86|net8.0', output)
        self.assertIn('REDIST:two|arm64|net10.0', output)


if __name__ == '__main__':
    unittest.main()
